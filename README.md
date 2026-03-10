## High-Level Object Conversion

The library provides a decorator `@lwp_object` for automatic conversion between Python dataclasses and Lua representation. This is useful when working with RPC calls that expect or return Lua-style objects.

### Basic Usage

```python
from pylwp2_serialization import lwp_object

@lwp_object
class Person:
    name: str
    age: int
    tags: list[str]
```

The decorator automatically:
- Makes the class a dataclass (if not already)
- Adds `from_lua` classmethod for creating Python instances from Lua representation
- Adds `to_lua` method for converting Python instances back to Lua representation

### Working with Converted Objects

```python
# Creating a Python object normally
person = Person(name="Alice", age=30, tags=["friend", "developer"])

# Converting to Lua representation (for RPC calls)
lua_person = person.to_lua()
# Result: LuaTable with:
#   b"name": b"Alice",
#   b"age": 30,
#   b"tags": LuaTable {1: b"friend", 2: b"developer"}

# Converting back from Lua representation
person2 = Person.from_lua(lua_person)
assert person2.name == "Alice"
```

### Supported Types

The converter handles the following Python types:

- **Primitive types**: `int`, `float`, `bool`, `str`, `None`
- **Containers**: `list[T]`, `dict[K, V]`
- **Generic types**: `List[int]`, `Dict[str, float]`, etc.
- **Union types**: `Union[int, str]` or `int | str` (Python 3.10+)
- **Any type**: `Any` (passes through without conversion)
- **Nested `@lwp_object` classes**: automatically converted recursively
- **Other objects**: passed through (will be handled by registry during serialization)

### ⚠️ Important Limitation: No Cycle Support

The current implementation **does not support cyclic references**. If your object graph contains cycles (e.g., object A references B, and B references A back), calling `to_lua()` or `from_lua()` will lead to infinite recursion and stack overflow.

```python
@lwp_object
class Node:
    name: str
    next: Optional['Node']  # This will cause recursion if cycles exist

# This will work (linear list):
node1 = Node("first", None)
node2 = Node("second", node1)
node2.to_lua()  # OK - no cycles

# This will cause infinite recursion:
node1.next = node2  # Create a cycle
node1.to_lua()  # ❌ RecursionError!
```

If you need to serialize cyclic structures, use the low-level serializer/deserializer directly, which supports cycles through session references.

### Encoding Support

String encoding can be specified at class level:

```python
@lwp_object(encoding='cp1251')
class RussianText:
    title: str
    content: str
```

Encoding resolution order:
1. `encoding` specified in `@lwp_object(encoding='...')`
2. `_encoding` parameter passed to `from_lua`/`to_lua`
3. Default UTF-8 (if nothing specified)

```python
# Override encoding at call time
lua_text = text.to_lua(_encoding='koi8-r')
text2 = RussianText.from_lua(lua_text, _encoding='koi8-r')
```

### Nested Objects Example

```python
@lwp_object(encoding='cp1251')
class Author:
    name: str
    email: str

@lwp_object
class Book:
    title: str
    author: Author  # nested object, uses its own encoding
    tags: list[str]

# All conversions work automatically with proper encodings
book = Book(
    title="Python Programming",
    author=Author(name="Иван Петров", email="ivan@example.com"),
    tags=["programming", "python"]
)

lua_book = book.to_lua()  # title: UTF-8, author.name: cp1251
```

### Error Handling

Conversion errors raise `ConversionError`:

```python
from pylwp2_serialization import ConversionError

try:
    person = Person.from_lua(invalid_data)
except ConversionError as e:
    print(f"Conversion failed: {e}")
    # e.g., "Failed to convert field 'age' of Person: Cannot convert str to int"
```

Common error cases:
- Type mismatch (e.g., expecting `int` but got `str`)
- Missing required fields (fields without defaults)
- Union type where value matches none of the options
- Invalid Lua representation structure

### Union Types Example

```python
from typing import Union

@lwp_object
class Flexible:
    value: Union[int, str, list[float]]

# All of these work:
f1 = Flexible(value=42)
f2 = Flexible(value="hello")
f3 = Flexible(value=[1.1, 2.2, 3.3])

# This raises ConversionError (no matching type):
f4 = Flexible(value=object())
```

### Implementation Notes

- The decorator uses `get_type_hints()` to properly resolve forward references
- Generic types are handled via `get_origin()` and `get_args()` from the `typing` module
- Union types are tried in order until one succeeds
- The converter functions (`_convert_to_lua` and `_convert_from_lua`) are internal and should not be called directly
- **Cyclic references are not supported** and will cause infinite recursion
