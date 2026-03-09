"""In-memory reader implementing the Reader protocol for LWP v2.4.

Ported from Lua original:
https://github.com/dsabdrashitov/lwp-serialization/blob/master/lwp/serialization/string_reader.lua
"""

from .errors import TransportError


class StringReader:
    """
    In-memory reader that implements the Reader protocol.

    Reads from a bytes object as if from a stream.
    Ported from Lua original StringReader class.

    Example:
        >>> reader = StringReader(b"\\x01\\x02\\x03")
        >>> data = reader.read(2)  # Returns b"\\x01\\x02"
    """

    def __init__(self, data: bytes):
        """
        Initialize reader with binary data.

        Args:
            data: Bytes to read from. Must be bytes, not str.

        Raises:
            TypeError: If data is not bytes.
        """
        if not isinstance(data, bytes):
            raise TypeError(f"StringReader expects bytes, got {type(data).__name__}")

        self._data = data
        self._pos = 0
        self._size = len(data)

    def read(self, n: int) -> bytes:
        """
        Read exactly n bytes from the internal buffer.

        Args:
            n: Number of bytes to read.

        Returns:
            bytes of length n.

        Raises:
            TransportError: If not enough data is available (EOF).
        """
        last = self._pos + n
        if last > self._size:
            raise TransportError(
                f"Unexpected end of stream: requested {n} bytes at position {self._pos}"
            )

        chunk = self._data[self._pos:last]
        self._pos = last
        return chunk
