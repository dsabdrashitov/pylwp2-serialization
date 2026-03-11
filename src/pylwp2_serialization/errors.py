# Exception classes for pylwp2-serialization

class SerializationError(Exception):
    """Base class for all serialization/deserialization errors."""
    pass


class ProtocolError(SerializationError):
    """Raised when the binary data violates the protocol format."""
    pass


class TransportError(SerializationError):
    """Raised for I/O or buffer issues (e.g., unexpected end of data)."""
    pass


class ConversionError(SerializationError):
    """Raised when type conversion between Python and Lua representations fails.

    Used by @lwp_object decorator and internal converters when:
    - Type mismatch (e.g., expecting int but got str)
    - Missing required fields in dataclass
    - Union type with no matching alternative
    - Invalid Lua representation structure
    """
    pass
