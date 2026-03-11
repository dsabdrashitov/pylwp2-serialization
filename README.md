# pylwp2-serialization

Python port of [lwp-serialization](https://github.com/dsabdrashitov/lwp-serialization) – a Lua library for binary serialization used in LWP RPC protocol (version 2.4).  
This library allows you to serialize Python objects into a binary format that is fully compatible with the original Lua implementation, and vice versa.

## Features

- Native support for `None`, `bool`, `int`, `float`, `bytes` and `LuaTable` (a Python mapping that mimics Lua tables).
- **Registry** – register arbitrary Python objects and transmit them as lightweight references (IDs).
- **@lwp_object** decorator – automatically convert Python dataclasses to/from Lua tables with configurable string encoding.
- Stream‑based (`Writer`/`Reader`) and string‑based (`encode`/`decode`) APIs.
- Full support for cyclic references and shared objects within a single serialization session.
- Strict adherence to the LWP v2.4 protocol, ensuring interoperability with Lua.

## Installation

```bash
pip install pylwp2-serialization
```

Or install from source:

```bash
git clone https://github.com/yourname/pylwp2-serialization.git
cd pylwp2-serialization
pip install .
```

## Quick Start

### Basic types

```python
from pylwp2_serialization import Codec

codec = Codec()

# Encode simple values
print(codec.encode(None))      # b'\x00'
print(codec.encode(True))      # b'\x02'
print(codec.encode(42))        # b'\xb0'  (0x90 + 42)
print(codec.encode(3.14))      # b'\x03\x1f\x85\xebQ\xb8\x1e\t@'

# Decode back
data = codec.encode([1, 2, 3])  # list is not directly supported – see LuaTable below
```

### Using LuaTable for arrays and dictionaries

```python
from pylwp2_serialization import LuaTable, Codec

codec = Codec()

# Array-like table (1‑based indices)
arr = LuaTable({1: 10, 2: 20, 3: 30})
data = codec.encode(arr)
restored = codec.decode(data)
print(restored[1])  # 10

# Dictionary-like table (keys can be any hashable type)
d = LuaTable()
d[b'name'] = b'John'
d[b'age'] = 30
data = codec.encode(d)
obj = codec.decode(data)
print(obj[b'name'].decode())  # John
print(obj[b'age'])             # 30
```

### Stream API (in‑memory)

```python
from pylwp2_serialization import LuaTable, StringWriter, StringReader, Codec

codec = Codec()
writer = StringWriter()
codec.write(LuaTable({b'key': b'value'}), writer)
raw = writer.to_bytes()

reader = StringReader(raw)
obj = codec.read(reader)
```

### Object references via Registry

```python
from pylwp2_serialization import Registry, Codec

registry = Registry()
shared = {"message": "hello"}        # any object can be registered
registry.register(shared)            # returns an ID (e.g., 0)

codec1 = Codec(registry)
data = codec1.encode(shared)         # serialized as a small link (0x50 + ID)

codec2 = Codec(registry)
received = codec2.decode(data)
print(received is shared)             # True – exact same object
```

### Automatic conversion with @lwp_object

```python
from pylwp2_serialization import lwp_object, Codec

@lwp_object
class Person:
    name: str
    age: int

person = Person(name="Alice", age=25)

# Convert to LuaTable and serialize
lua_repr = person.to_lua()           # bytes keys, encoded with UTF-8
data = Codec().encode(lua_repr)

# Deserialize back to LuaTable, then to Person
restored_table = Codec().decode(data)
person2 = Person.from_lua(restored_table)
print(person2.name)  # Alice
```

You can also specify a custom string encoding:

```python
@lwp_object(encoding='cp1251')
class RussianPerson:
    name: str
    age: int
```

## API Overview

### `Codec(registry=None)`
High‑level interface combining `Serializer` and `Deserializer`.
- `encode(obj) -> bytes`
- `decode(data: bytes) -> Any`
- `write(obj, writer: Writer) -> None`
- `read(reader: Reader) -> Any`

### `Registry()`
Bidirectional mapping between objects and integer IDs.
- `register(obj) -> int | None` – returns ID (new or existing).
- `unregister(obj) -> None`
- `get_id(obj) -> int | None`
- `get_obj(id: int) -> Any`
- `clear()`

### `LuaTable([iterable])`
Mutable mapping that mimics Lua tables.
- Keys can be any hashable type (including other `LuaTable` instances).
- Equality and hashing are based on object identity (like in Lua).
- Preserves insertion order.

### `StringWriter()` / `StringReader(data)`
In‑memory implementations of `Writer` and `Reader` protocols.
- `StringWriter().write(bytes)` / `to_bytes() -> bytes`
- `StringReader(data).read(n) -> bytes`

### `@lwp_object(cls, *, encoding=None)`
Class decorator that adds `from_lua` and `to_lua` methods.
- `to_lua(_encoding=None) -> LuaTable`
- `classmethod from_lua(lua_obj, _encoding=None) -> cls`

### Exceptions
All inherit from `SerializationError`:
- `ProtocolError` – invalid binary data.
- `TransportError` – I/O or buffer issues.
- `ConversionError` – type conversion failures in `@lwp_object`.

## Links

- [Original Lua library](https://github.com/dsabdrashitov/lwp-serialization)
- [LWP protocol documentation](https://github.com/dsabdrashitov/lwp-serialization/blob/master/README.md) (in the original repo)
