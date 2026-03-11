"""
pylwp2-serialization - Python port of lwp-serialization (Lua RPC serialization library)

Implements LWP protocol v2.4 for serializing Python objects to binary format
compatible with Lua LWP library.

Main components:
- Codec: High-level interface with encode/decode methods
- Serializer/Deserializer: Low-level stream-based serialization
- Registry: Manages references to non-serializable objects
- LuaTable: Python representation of Lua tables
- StringReader/StringWriter: In-memory implementations of Reader/Writer protocols
- @lwp_object: Decorator for automatic Python/Lua object conversion

Exceptions:
- SerializationError: Base class for all errors
- ProtocolError: Data violates LWP protocol
- TransportError: I/O or buffer errors
- ConversionError: Type conversion errors in @lwp_object
"""

from .codec import Codec
from .deserializer import Deserializer
from .errors import ProtocolError, SerializationError, TransportError, ConversionError
from .lua_table import LuaTable
from .reader import Reader
from .registry import Registry
from .serializer import Serializer
from .string_reader import StringReader
from .string_writer import StringWriter
from .lwp_object import lwp_object
