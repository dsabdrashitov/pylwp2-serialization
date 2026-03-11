# AI Context for pylwp2-serialization

This document provides an architectural overview and key implementation details of the `pylwp2-serialization` library. It is intended to help AI assistants quickly understand the codebase and give accurate advice.

## Project Overview

`pylwp2-serialization` is a Python port of the Lua library [lwp-serialization](https://github.com/dsabdrashitov/lwp-serialization). It implements the binary serialization format of LWP protocol version 2.4, enabling Python objects to be exchanged with Lua applications over RPC.

The library is **strictly typed** (Python 3.10+) and consists of several modules that together provide both high‑level (`Codec`) and low‑level (`Serializer`/`Deserializer`) APIs.

## Module Structure

| Module | Responsibility |
|--------|----------------|
| `__init__.py` | Exports public classes and exceptions. |
| `codec.py` | `Codec` – facade combining serializer/deserializer with `encode`/`decode` and stream methods. |
| `serializer.py` | `Serializer` – writes Python objects to a `Writer` following the LWP protocol. |
| `deserializer.py` | `Deserializer` – reads from a `Reader` and reconstructs Python objects. |
| `registry.py` | `Registry` – bidirectional mapping between arbitrary objects and integer IDs (used for cross‑session references). |
| `lua_table.py` | `LuaTable` – a mapping that mimics Lua tables (identity‑based equality/hashing, preserves order). |
| `lwp_object.py` | `@lwp_object` decorator – adds `to_lua`/`from_lua` methods to dataclasses for automatic conversion. |
| `converters.py` | Internal helpers for `@lwp_object` – convert Python values to Lua representations and vice versa. |
| `reader.py` / `writer.py` | Protocol definitions for binary I/O (`Reader` and `Writer`). |
| `string_reader.py` / `string_writer.py` | In‑memory implementations of the protocols. |
| `constants.py` | LWP protocol constants (header bytes, limits). |
| `errors.py` | Exception hierarchy: `SerializationError` (base), `ProtocolError`, `TransportError`, `ConversionError`. |

## Key Classes and Their Interactions

### `Codec`
- Holds a `Registry`, a `Serializer` and a `Deserializer`.
- Provides `encode(obj)` → `bytes` and `decode(data: bytes)` → `obj`.
- Also offers stream methods `write(obj, writer)` and `read(reader)`.

### `Serializer`
- Maintains a dispatch table mapping Python types to writer methods.
- During serialization, it first checks if the object is registered (via `Registry.get_id`). If yes, it writes a **link** (reference) instead of the object itself.
- For native types (`None`, `bool`, `int`, `float`, `bytes`, `LuaTable`), it writes the appropriate protocol markers.
- Tracks objects already seen in the current session using a `seen: Dict[int, int]` mapping object id → session reference ID (positive). When an object is encountered again, it writes a **back‑reference** (negative link ID = -seen[obj_id]).
- Raises `ProtocolError` for unsupported types.

### `Deserializer`
- Builds a dispatch table mapping header bytes to reader methods.
- Maintains a `seen: List[Any]` of already reconstructed objects (order matches session reference IDs: index 0 → ref ID 1, etc.).
- For a link:
  - Non‑negative ID → fetch from `Registry.get_obj(id)`.
  - Negative ID → compute index = -id - 1 and return `seen[index]`.
- Tables are read by first appending an empty `LuaTable` to `seen`, then reading key‑value pairs until a `nil` key is encountered.

### `Registry`
- Stores `obj ↔ id` mappings.
- IDs are non‑negative integers assigned sequentially starting from 0.
- Used to serialize objects that are not natively supported (e.g., functions, custom class instances) by sending only their ID.
- The same registry instance must be used on both ends for correct reconstruction.

### `LuaTable`
- Inherits from `collections.abc.MutableMapping`.
- **Identity‑based** `__hash__` and `__eq__` (like Lua tables): two tables with the same contents are considered different unless they are the same object.
- Preserves insertion order (like Python `dict` since 3.7).
- Used as the sole container for tables; Python `list`/`dict` are **not** automatically converted.

### `@lwp_object` Decorator
- Converts a dataclass into a form representable as a Lua table.
- Adds two methods:
  - `to_lua(_encoding=None) -> LuaTable` – converts each field to a Lua value:
    - Field name → encoded to `bytes` using the resolved encoding.
    - Field value → recursively passed through `_convert_to_lua` (which handles `str`→`bytes`, `list`→`LuaTable`, `dict`→`LuaTable`, and calls `to_lua` on nested `@lwp_object` instances).
  - `classmethod from_lua(lua_obj, _encoding=None) -> T` – reconstructs an instance:
    - Expects `lua_obj` to be a `LuaTable`.
    - For each field, looks up the key (field name encoded to `bytes`) and converts the value using `_convert_from_lua`.
- **Encoding resolution order**:
  1. `encoding` parameter of the decorator (fixed at class definition).
  2. `_encoding` argument passed to the method.
  3. `DEFAULT_ENCODING = 'utf-8'`.
- If the class is not already a dataclass, `@lwp_object` applies `@dataclass` automatically.

## Serialization Flow (Detailed)

1. `Serializer.write(obj, writer)` is called.
2. `_serialize(val, writer, seen)` is invoked recursively.
3. **Step 1 – Registry check**: `reg_id = self._registry.get_id(val)`. If not `None`, write a link (call `_write_link_id(reg_id, writer)`) and return.
4. **Step 2 – Type dispatch**: Look up `type(val)` in `self._dispatch`. If found, call the corresponding handler.
   - Handlers for `None`, `bool`, `int`, `float`, `bytes`, `LuaTable`.
5. **Step 3 – Unsupported type**: Raise `ProtocolError`.
6. **Handler for `LuaTable`**:
   - Check for cycles: if `id(val)` in `seen`, write a back‑reference (`_write_link_id(-seen[id(val)], writer)`).
   - Otherwise, assign a new session reference ID: `ref_id = len(seen) + 1`, store `seen[id(val)] = ref_id`.
   - Write `TABLE_START` marker.
   - Iterate over items. For each key `k` and value `v`:
     - Ensure `k` is not `None` (would be mistaken for table terminator).
     - Recursively `_serialize(k, writer, seen)` and `_serialize(v, writer, seen)`.
   - Write `nil` key to terminate.
7. **Link writing**: `_write_link_id(link_id, writer)` chooses the smallest possible encoding:
   - If `0 <= link_id <= MAX_SMALL_LNK` (63) → small link header (`SMALL_LNK_START + link_id`).
   - Otherwise, depending on range, write `LNK_I*` header + signed integer.

## Deserialization Flow (Detailed)

1. `Deserializer.read(reader)` is called.
2. `_deserialize(reader, seen)` is invoked recursively.
3. Read a header byte, look up handler in `self._dispatch`. If not found, raise `ProtocolError`.
4. Handlers for primitive types read the necessary data and return the value.
5. **Link handlers** (`_read_lnk_i*`):
   - Read the link ID.
   - Call `_resolve_link(link_id, seen)`.
     - If `link_id >= 0`: return `self._registry.get_obj(link_id)` (or raise if not found).
     - If `link_id < 0`: compute index = `-link_id - 1` and return `seen[index]` (or raise if out of range).
6. **Table handler** (`_read_table`):
   - Create an empty `LuaTable` and append it to `seen` (so cycles can refer to it).
   - Loop:
     - Read a key via `_deserialize(reader, seen)`.
     - If key is `None`, break (end of table).
     - Read a value via `_deserialize(reader, seen)`.
     - Set `table[key] = value`.
   - Return the table.

## Registry and References

- **Registry references** (non‑negative IDs) are used for objects that outlive a single serialization session (e.g., functions, shared objects).
- **Session back‑references** (negative IDs) are used for objects that appear multiple times within one serialization (including cycles). The ID is `-ref_id`, where `ref_id` is the 1‑based index of the object in the `seen` list.

## LuaTable Specifics

- Keys can be **any hashable type**, but note:
  - `None` is prohibited as a key because it is used as the table terminator in the protocol.
  - In the protocol, table keys can be any serializable type; after deserialization, they become Python objects (e.g., `int`, `bytes`, `LuaTable`).
- **Equality**: Two `LuaTable` instances are equal **only if they are the same object**. This matches Lua's semantics and is crucial for correct cycle handling.

## @lwp_object Conversion Rules

- **Primitive types**: passed through unchanged (`int`, `float`, `bool`).
- **`str`** → encoded to `bytes` using the resolved encoding.
- **`list`** → converted to a `LuaTable` with integer keys starting from 1 (preserving order).
- **`dict`** → converted to a `LuaTable` with all keys/values recursively converted.
- **Nested `@lwp_object` instances**: their `to_lua()` method is called.
- **Other objects**: left as‑is; they will be handled by the registry during serialization.

## Error Handling

All exceptions inherit from `SerializationError`.
- **`ProtocolError`**: raised when the binary data violates the protocol (invalid header, broken link, unsupported type).
- **`TransportError`**: raised by `Reader`/`Writer` implementations for I/O issues (e.g., unexpected EOF).
- **`ConversionError`**: raised during `@lwp_object` conversion when types mismatch, fields are missing, or union type resolution fails.

## LWP Protocol v2.4 Summary

The binary format is described in the original Lua library. Key points:
- Header bytes determine the type and encoding of the following data.
- **Nil**: `0x00`
- **Booleans**: `0x01` (false), `0x02` (true)
- **Float64**: `0x03` + 8 bytes little‑endian double
- **Integers**:
  - Small ints 0–110: `0x90 + value`
  - Larger ints: header `0x04`–`0x07` + signed integer of corresponding width (little‑endian)
- **Strings** (binary data):
  - Small strings length 0–63: `0x10 + length` + bytes
  - Longer strings: header `0x08`–`0x0B` + unsigned length + bytes
- **Links**:
  - Small link ID 0–63: `0x50 + id`
  - Larger links: header `0x0C`–`0x0F` + signed ID
- **Tables**: `0xFF` followed by key‑value pairs, terminated by a `nil` key.

## Important Notes for Developers

- **Strings are never serialized directly**. Use `bytes` for string data, or rely on `@lwp_object` to encode/decode `str` fields.
- **Lists and dicts** are not natively supported. Wrap them in `LuaTable` or use `@lwp_object` with appropriate type hints (`list[T]`, `dict[K, V]`).
- The `@lwp_object` decorator can be used with or without parentheses; it automatically applies `@dataclass` if needed.
- When implementing custom `Reader`/`Writer`, they must raise `TransportError` on failures.
- The `Registry` is **not** thread‑safe by default; external synchronization may be needed if used across threads.
- Session reference IDs are 1‑based (the first object seen gets ID 1). This matches the Lua implementation.
