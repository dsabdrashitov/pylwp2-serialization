
class StringWriter:
    """
    In-memory writer that implements the Writer protocol.

    Accumulates written bytes and can return them as a bytes object.
    Ported from Lua original StringWriter class.

    Example:
        >>> writer = StringWriter()
        >>> writer.write(b"\\x01\\x02")
        >>> writer.write(b"\\x03")
        >>> result = writer.to_bytes()  # Returns b"\\x01\\x02\\x03"
    """

    def __init__(self):
        """Initialize writer with empty buffer."""
        self._buffers = []  # List of bytes chunks
        self._size = 0

    def write(self, data: bytes) -> None:
        """
        Append bytes to the internal buffer.

        Args:
            data: Bytes to write.

        Raises:
            TypeError: If data is not bytes.
        """
        if not isinstance(data, bytes):
            raise TypeError(f"StringWriter.write expects bytes, got {type(data).__name__}")

        self._buffers.append(data)
        self._size += len(data)

    def to_bytes(self) -> bytes:
        """
        Return all written data as a single bytes object.

        Returns:
            Concatenated bytes of all write operations.
        """
        return b''.join(self._buffers)

    def __len__(self) -> int:
        """Return total number of bytes written."""
        return self._size
