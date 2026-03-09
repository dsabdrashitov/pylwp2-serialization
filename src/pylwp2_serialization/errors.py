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
