"""High-level Codec interface for LWP v2.4 serialization.

Combines serializer and deserializer with convenient encode/decode methods.
Ported from Lua original:
https://github.com/dsabdrashitov/lwp-serialization/blob/master/lwp/serialization/codec.lua
"""

from typing import Any, Optional

from .deserializer import Deserializer
from .registry import Registry
from .serializer import Serializer
from .string_reader import StringReader
from .string_writer import StringWriter
from .writer import Writer
from .reader import Reader


class Codec:
    # noinspection PyUnresolvedReferences
    """
    High-level interface combining serializer and deserializer.

    Provides both stream-based (write/read) and string-based (encode/decode)
    APIs for LWP serialization.

    Important:
        - The LWP protocol works with binary strings (`bytes`). Plain Python
          `str` objects are **not** supported directly. If you need to
          serialize text, encode it to `bytes` explicitly (e.g., using UTF-8).
        - Only the following types are natively supported:
            `None`, `bool`, `int`, `float`, `bytes`, and `LuaTable`.
        - Arbitrary Python objects can be serialized by registering them in a
          `Registry` and passing the same registry to the `Codec`. They will
          be transmitted as references (IDs) and restored from the registry on
          the receiving side.
        - Python `list` or `dict` are **not** automatically converted. Use
          `LuaTable` to represent Lua tables (which can act as both arrays
          and dictionaries). See examples below.

    Examples:
        Basic usage with built‑in types:

        >>> from pylwp2_serialization import Codec
        >>> codec = Codec()
        >>>
        >>> # Encode simple values
        >>> codec.encode(None)
        b'\\x00'
        >>> codec.encode(True)
        b'\\x02'
        >>> codec.encode(42)          # small integer
        b'\\xb0'                       # 0x90 + 42
        >>> codec.encode(3.14)
        b'\\x03\\x1f\\x85\\xebQ\\xb8\\x1e\\t@'

        Using `LuaTable` to serialize array‑like and map‑like data:

        >>> from pylwp2_serialization import LuaTable
        >>>
        >>> # Create a Lua table acting as an array (1‑based indices)
        >>> array_table = LuaTable({1: 10, 2: 20, 3: 30})
        >>> data = codec.encode(array_table)
        >>> decoded = codec.decode(data)
        >>> print(decoded)
        LuaTable({1: 10, 2: 20, 3: 30})
        >>> decoded[1]
        10
        >>>
        >>> # Create a Lua table acting as a dictionary
        >>> dict_table = LuaTable()
        >>> dict_table[b'name'] = b'John'
        >>> dict_table[b'age'] = 30
        >>> data = codec.encode(dict_table)
        >>> obj = codec.decode(data)
        >>> print(obj[b'name'].decode('utf-8'))
        John
        >>> print(obj[b'age'])
        30

        Stream API example:

        >>> from pylwp2_serialization import StringWriter, StringReader
        >>> writer = StringWriter()
        >>> codec.write(array_table, writer)
        >>> raw_bytes = writer.to_bytes()
        >>>
        >>> reader = StringReader(raw_bytes)
        >>> restored = codec.read(reader)
        >>> restored[2]
        20

        Using a registry to share objects by reference:

        >>> from pylwp2_serialization import Registry
        >>> registry = Registry()
        >>> shared_obj = {"message": "hello"}   # any object can be registered
        >>> registry.register(shared_obj)        # returns an ID (e.g., 0)
        >>>
        >>> codec_with_reg = Codec(registry)
        >>> # The object is serialized as a small link (0x50 + ID)
        >>> data = codec_with_reg.encode(shared_obj)
        >>>
        >>> # On the receiving side, use the same registry
        >>> other_codec = Codec(registry)
        >>> received = other_codec.decode(data)
        >>> received is shared_obj   # the exact same object
        True
        >>>
        >>> # Using @lwp_object for automatic conversion
        >>> from pylwp2_serialization import lwp_object
        >>>
        >>> @lwp_object
        ... class Person:
        ...     name: str
        ...     age: int
        ...
        >>> person = Person(name="Alice", age=25)
        >>> data = codec.encode(person.to_lua())
        >>> obj = codec.decode(data)
        >>> print(obj)  # LuaTable representation
        LuaTable({b'name': b'Alice', b'age': 25})
        >>>
        >>> # Convert back to Python object
        >>> person2 = Person.from_lua(obj)
        >>> print(person2.name)
        Alice
    """

    def __init__(self, registry: Optional[Registry] = None):
        """
        Initialize Codec with optional shared registry.

        Args:
            registry: Optional shared Registry object. If not provided,
                     creates a new empty registry.
        """
        self._registry = registry or Registry()
        self._serializer = Serializer(self._registry)
        self._deserializer = Deserializer(self._registry)

    # ------------------------------------------------------------------
    # Stream API
    # ------------------------------------------------------------------

    def write(self, data: Any, writer: Writer) -> None:
        """
        Serialize data into a writer.

        Args:
            data: Object to serialize.
            writer: Writer instance to write to.

        Raises:
            SerializationError: If serialization fails.
            TransportError: If writer operation fails.
        """
        self._serializer.write(data, writer)

    def read(self, reader: Reader) -> Any:
        """
        Deserialize data from a reader.

        Args:
            reader: Reader instance to read from.

        Returns:
            Deserialized object.

        Raises:
            SerializationError: If deserialization fails.
            TransportError: If reader operation fails.
        """
        return self._deserializer.read(reader)

    # ------------------------------------------------------------------
    # String API
    # ------------------------------------------------------------------

    def encode(self, obj: Any) -> bytes:
        """
        Encode an object into a binary string.

        Args:
            obj: Object to serialize.

        Returns:
            bytes object containing serialized data.

        Raises:
            SerializationError: If serialization fails.
        """
        writer = StringWriter()
        self._serializer.write(obj, writer)
        return writer.to_bytes()

    def decode(self, data: bytes) -> Any:
        """
        Decode an object from a binary string.

        Args:
            data: Bytes to deserialize.

        Returns:
            Deserialized object.

        Raises:
            TypeError: If data is not bytes.
            SerializationError: If deserialization fails.
        """
        if not isinstance(data, bytes):
            raise TypeError(f"Codec.decode expects bytes, got {type(data).__name__}")

        reader = StringReader(data)
        return self._deserializer.read(reader)
