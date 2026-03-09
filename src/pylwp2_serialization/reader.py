from typing import Protocol


class Reader(Protocol):
    """Interface for reading binary data from a stream."""

    def read(self, n: int) -> bytes:
        """
        Read exactly n bytes from the underlying stream.

        Args:
            n: number of bytes to read.

        Returns:
            bytes of length n.

        Raises:
            TransportError: if not enough data is available or other error occurs.
        """
        ...
