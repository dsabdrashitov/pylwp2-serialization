"""
Low-level deserializer for LWP protocol v2.4.
Reconstructs Python objects from binary stream.
"""
import struct
from typing import Any, Callable, Dict, List, Optional

from .constants import (
    NIL, FALSE, TRUE, FLOAT64,
    I8, I16, I32, I64,
    STR_I1, STR_I2, STR_I4, STR_I8,
    LNK_I1, LNK_I2, LNK_I4, LNK_I8,
    SMALL_STR_START, SMALL_LNK_START, SMALL_INT_START,
    MAX_SMALL_STR, MAX_SMALL_LNK, MAX_SMALL_INT,
    TABLE_START,
)
from .errors import ProtocolError
from .lua_table import LuaTable
from .registry import Registry
from .reader import Reader


class Deserializer:
    """Deserializes Python objects from binary stream using LWP v2.4."""

    def __init__(self, registry: Optional[Registry] = None):
        """
        Args:
            registry: Optional registry for resolving global references.
                     If not provided, creates a new empty registry.
        """
        self._registry = registry or Registry()
        self._dispatch = self._build_dispatch_table()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def read(self, reader: Reader) -> Any:
        """
        Deserialize an object from the reader.

        Args:
            reader: Binary data reader implementing the Reader protocol.

        Returns:
            Deserialized Python object.

        Raises:
            ProtocolError: if the data violates the protocol format.
            TransportError: from the underlying reader if it fails.
        """
        # List of already deserialized objects (for back references)
        seen: List[Any] = []

        try:
            return self._deserialize(reader, seen)
        except struct.error as e:
            # Catch packing errors and wrap as protocol errors
            raise ProtocolError(f"struct unpacking error: {e}") from e
        # TransportError (from reader) is propagated as is

    # ------------------------------------------------------------------
    # Core deserialization logic
    # ------------------------------------------------------------------

    def _deserialize(self, reader: Reader, seen: List[Any]) -> Any:
        """
        Internal recursive deserialization.

        Reads a header byte, looks up handler in dispatch table,
        and calls it to read the actual value.
        """
        header = reader.read(1)[0]  # bytes index gives int in Python
        handler = self._dispatch.get(header)
        if handler is None:
            raise ProtocolError(f"Invalid header: 0x{header:02X}")
        return handler(reader, seen)

    # ------------------------------------------------------------------
    # Dispatch table construction
    # ------------------------------------------------------------------

    def _build_dispatch_table(self) -> Dict[int, Callable]:
        """
        Build dispatch table mapping header bytes to handler functions.

        Handlers have signature: (reader: Reader, seen: List[Any]) -> Any
        """
        dispatch = dict()

        # 0x00: NIL / Table terminator
        dispatch[NIL] = self._read_nil

        # Specials
        dispatch[FALSE] = self._read_false
        dispatch[TRUE] = self._read_true
        dispatch[FLOAT64] = self._read_float64

        # Fixed integers
        dispatch[I8] = self._read_i8
        dispatch[I16] = self._read_i16
        dispatch[I32] = self._read_i32
        dispatch[I64] = self._read_i64

        # Fixed strings (length-prefixed)
        dispatch[STR_I1] = self._read_str_i1
        dispatch[STR_I2] = self._read_str_i2
        dispatch[STR_I4] = self._read_str_i4
        dispatch[STR_I8] = self._read_str_i8

        # Links (references)
        dispatch[LNK_I1] = self._read_lnk_i1
        dispatch[LNK_I2] = self._read_lnk_i2
        dispatch[LNK_I4] = self._read_lnk_i4
        dispatch[LNK_I8] = self._read_lnk_i8

        # Small strings (0x10 - 0x4F) - length encoded in header
        for i in range(MAX_SMALL_STR + 1):
            dispatch[SMALL_STR_START + i] = self._make_small_str_handler(i)

        # Small links (0x50 - 0x8F) - registry ID encoded in header
        for i in range(MAX_SMALL_LNK + 1):
            dispatch[SMALL_LNK_START + i] = self._make_small_lnk_handler(i)

        # Small integers (0x90 - 0xFE) - value encoded in header
        for i in range(MAX_SMALL_INT + 1):
            dispatch[SMALL_INT_START + i] = self._make_small_int_handler(i)

        # 0xFF: Table start
        dispatch[TABLE_START] = self._read_table

        return dispatch

    # ------------------------------------------------------------------
    # Factory methods for range handlers
    # ------------------------------------------------------------------

    @staticmethod
    def _make_small_str_handler(length: int) -> Callable:
        """Create a reader for small string of fixed length."""
        def handler(reader: Reader, _seen: List[Any]) -> bytes:
            return reader.read(length)
        return handler

    def _make_small_lnk_handler(self, link_id: int) -> Callable:
        """Create a reader for small link with fixed ID."""
        def handler(_reader: Reader, seen: List[Any]) -> Any:
            return self._resolve_link(link_id, seen)
        return handler

    @staticmethod
    def _make_small_int_handler(value: int) -> Callable:
        """Create a reader for small integer with fixed value."""
        def handler(_reader: Reader, _seen: List[Any]) -> int:
            return value
        return handler

    # ------------------------------------------------------------------
    # Link resolution
    # ------------------------------------------------------------------

    def _resolve_link(self, link_id: int, seen: List[Any]) -> Any:
        """
        Resolve a link ID to an actual object.

        Args:
            link_id: Link ID (positive for registry, negative for session)
            seen: List of already deserialized objects

        Returns:
            Referenced object

        Raises:
            ProtocolError: if the link cannot be resolved
        """
        if link_id >= 0:
            # Registry link
            obj = self._registry.get_obj(link_id)
            if obj is None:
                raise ProtocolError(f"Broken link: Registry ID {link_id} not found")
            return obj
        else:
            # Session link (back reference)
            # Session IDs are 1-based negative indices: -1 -> index 0, -2 -> index 1, etc.
            idx = -link_id - 1
            if idx >= len(seen):
                raise ProtocolError(f"Broken link: Session ID {link_id} out of range")
            return seen[idx]

    # ------------------------------------------------------------------
    # Primitive type readers
    # ------------------------------------------------------------------

    @staticmethod
    def _read_nil(_reader: Reader, _seen: List[Any]) -> None:
        """Read nil value."""
        return None

    @staticmethod
    def _read_false(_reader: Reader, _seen: List[Any]) -> bool:
        """Read false boolean."""
        return False

    @staticmethod
    def _read_true(_reader: Reader, _seen: List[Any]) -> bool:
        """Read true boolean."""
        return True

    @staticmethod
    def _read_float64(reader: Reader, _seen: List[Any]) -> float:
        """Read 64-bit float (double)."""
        data = reader.read(8)
        return struct.unpack("<d", data)[0]

    @staticmethod
    def _read_i8(reader: Reader, _seen: List[Any]) -> int:
        """Read 8-bit signed integer."""
        data = reader.read(1)
        return struct.unpack("<b", data)[0]

    @staticmethod
    def _read_i16(reader: Reader, _seen: List[Any]) -> int:
        """Read 16-bit signed integer."""
        data = reader.read(2)
        return struct.unpack("<h", data)[0]

    @staticmethod
    def _read_i32(reader: Reader, _seen: List[Any]) -> int:
        """Read 32-bit signed integer."""
        data = reader.read(4)
        return struct.unpack("<i", data)[0]

    @staticmethod
    def _read_i64(reader: Reader, _seen: List[Any]) -> int:
        """Read 64-bit signed integer."""
        data = reader.read(8)
        return struct.unpack("<q", data)[0]

    # ------------------------------------------------------------------
    # String readers
    # ------------------------------------------------------------------

    @staticmethod
    def _read_str_i1(reader: Reader, _seen: List[Any]) -> bytes:
        """Read string with 8-bit length."""
        len_data = reader.read(1)
        length = struct.unpack("<B", len_data)[0]  # Unsigned for length
        return reader.read(length)

    @staticmethod
    def _read_str_i2(reader: Reader, _seen: List[Any]) -> bytes:
        """Read string with 16-bit length."""
        len_data = reader.read(2)
        length = struct.unpack("<H", len_data)[0]  # Unsigned for length
        return reader.read(length)

    @staticmethod
    def _read_str_i4(reader: Reader, _seen: List[Any]) -> bytes:
        """Read string with 32-bit length."""
        len_data = reader.read(4)
        length = struct.unpack("<I", len_data)[0]  # Unsigned for length
        return reader.read(length)

    @staticmethod
    def _read_str_i8(reader: Reader, _seen: List[Any]) -> bytes:
        """Read string with 64-bit length."""
        len_data = reader.read(8)
        length = struct.unpack("<Q", len_data)[0]  # Unsigned for length
        return reader.read(length)

    # ------------------------------------------------------------------
    # Link readers
    # ------------------------------------------------------------------

    def _read_lnk_i1(self, reader: Reader, seen: List[Any]) -> Any:
        """Read link with 8-bit signed ID."""
        data = reader.read(1)
        link_id = struct.unpack("<b", data)[0]
        return self._resolve_link(link_id, seen)

    def _read_lnk_i2(self, reader: Reader, seen: List[Any]) -> Any:
        """Read link with 16-bit signed ID."""
        data = reader.read(2)
        link_id = struct.unpack("<h", data)[0]
        return self._resolve_link(link_id, seen)

    def _read_lnk_i4(self, reader: Reader, seen: List[Any]) -> Any:
        """Read link with 32-bit signed ID."""
        data = reader.read(4)
        link_id = struct.unpack("<i", data)[0]
        return self._resolve_link(link_id, seen)

    def _read_lnk_i8(self, reader: Reader, seen: List[Any]) -> Any:
        """Read link with 64-bit signed ID."""
        data = reader.read(8)
        link_id = struct.unpack("<q", data)[0]
        return self._resolve_link(link_id, seen)

    # ------------------------------------------------------------------
    # Table reader
    # ------------------------------------------------------------------

    def _read_table(self, reader: Reader, seen: List[Any]) -> LuaTable:
        """
        Read a Lua table.

        Format: TABLE_START followed by key-value pairs,
        terminated by a NIL key.
        """
        table = LuaTable()
        seen.append(table)  # Add to seen before reading contents (for cycles)

        while True:
            key = self._deserialize(reader, seen)
            if key is None:
                # NIL key marks end of table
                break
            value = self._deserialize(reader, seen)
            table[key] = value

        return table
