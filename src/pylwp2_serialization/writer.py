from typing import Protocol


class Writer(Protocol):
    """Interface for writing binary data to a stream."""

    def write(self, data: bytes) -> None:
        """
        Write bytes to the underlying stream.

        Args:
            data: bytes to write.

        Raises:
            TransportError: if the write operation fails.
        """
        ...
