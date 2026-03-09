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

        Example:
            >>> codec = Codec()
            >>> # String API
            >>> data = codec.encode({"key": "value"})
            >>> obj = codec.decode(data)
            >>> # Stream API
            >>> codec.write(obj, some_writer)
            >>> obj2 = codec.read(some_reader)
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
