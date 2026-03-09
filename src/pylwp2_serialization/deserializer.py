import struct
from typing import Any, Callable, Dict, Optional

from .constants import (
    NIL, FALSE, TRUE, FLOAT64,
    I8, I16, I32, I64,
    STR_I1, STR_I2, STR_I4, STR_I8,
    LNK_I1, LNK_I2, LNK_I4, LNK_I8,
    SMALL_STR_START, SMALL_LNK_START, SMALL_INT_START,
    MAX_SMALL_STR, MAX_SMALL_LNK, MAX_SMALL_INT,
    TABLE_START,
)
from .errors import ProtocolError, TransportError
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
            TransportError: if the underlying reader fails.
        """
        # Context for current deserialization session
        ctx = {"seen": []}  # List of already deserialized objects (for back references)

        try:
            return self._deserialize(reader, ctx)
        except struct.error as e:
            # Catch packing errors and wrap as protocol errors
            raise ProtocolError(f"struct unpacking error: {e}") from e
        # TransportError (from reader) is propagated as is

    # ------------------------------------------------------------------
    # Core deserialization logic
    # ------------------------------------------------------------------

    def _deserialize(self, reader: Reader, ctx: Dict) -> Any:
        """
        Internal recursive deserialization.

        Reads a header byte, looks up handler in dispatch table,
        and calls it to read the actual value.
        """
        header = self._read_byte(reader)
        handler = self._dispatch.get(header)
        if handler is None:
            raise ProtocolError(f"Invalid header: 0x{header:02X}")
        return handler(reader, ctx)

    # ------------------------------------------------------------------
    # Dispatch table construction
    # ------------------------------------------------------------------

    def _build_dispatch_table(self) -> Dict[int, Callable]:
        """
        Build dispatch table mapping header bytes to handler functions.

        Handlers have signature: (reader: Reader, ctx: Dict) -> Any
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
            dispatch[SMALL_STR_START + i] = self._make_small_str_reader(i)

        # Small links (0x50 - 0x8F) - registry ID encoded in header
        for i in range(MAX_SMALL_LNK + 1):
            dispatch[SMALL_LNK_START + i] = self._make_small_lnk_reader(i)

        # Small integers (0x90 - 0xFE) - value encoded in header
        for i in range(MAX_SMALL_INT + 1):
            dispatch[SMALL_INT_START + i] = self._make_small_int_reader(i)

        # 0xFF: Table start
        dispatch[TABLE_START] = self._read_table

        return dispatch

    # ------------------------------------------------------------------
    # Helper methods
    # ------------------------------------------------------------------

    @staticmethod
    def _read_byte(reader: Reader) -> int:
        """Read exactly one byte and return as integer."""
        data = reader.read(1)
        if len(data) != 1:
            raise TransportError("Unexpected end of data")
        return data[0]  # bytes index gives int in Python

    @staticmethod
    def _read_bytes(reader: Reader, n: int) -> bytes:
        """Read exactly n bytes."""
        data = reader.read(n)
        if len(data) != n:
            raise TransportError(f"Expected {n} bytes, got {len(data)}")
        return data

    # ------------------------------------------------------------------
    # Factory methods for range handlers
    # ------------------------------------------------------------------

    def _make_small_str_reader(self, length: int) -> Callable:
        """Create a reader for small string of fixed length."""
        def reader(_reader: Reader, _ctx: Dict) -> bytes:
            return self._read_bytes(_reader, length)
        return reader

    def _make_small_lnk_reader(self, link_id: int) -> Callable:
        """Create a reader for small link with fixed ID."""
        def reader(_reader: Reader, ctx: Dict) -> Any:
            return self._resolve_link(link_id, ctx)
        return reader

    @staticmethod
    def _make_small_int_reader(value: int) -> Callable:
        """Create a reader for small integer with fixed value."""
        def reader(_reader: Reader, _ctx: Dict) -> int:
            return value
        return reader

    # ------------------------------------------------------------------
    # Link resolution
    # ------------------------------------------------------------------

    def _resolve_link(self, link_id: int, ctx: Dict) -> Any:
        """
        Resolve a link ID to an actual object.

        Args:
            link_id: Link ID (positive for registry, negative for session)
            ctx: Deserialization context with 'seen' list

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
            # In Lua, seen[-id] gives the object. We store objects in a list,
            # and session IDs are 1-based negative indices: -1 -> index 0, -2 -> index 1, etc.
            idx = -link_id - 1
            seen_list = ctx["seen"]
            if idx < 0 or idx >= len(seen_list):
                raise ProtocolError(f"Broken link: Session ID {link_id} out of range")
            return seen_list[idx]

    # ------------------------------------------------------------------
    # Primitive type readers
    # ------------------------------------------------------------------

    @staticmethod
    def _read_nil(_reader: Reader, _ctx: Dict) -> None:
        """Read nil value."""
        return None

    @staticmethod
    def _read_false(_reader: Reader, _ctx: Dict) -> bool:
        """Read false boolean."""
        return False

    @staticmethod
    def _read_true(_reader: Reader, _ctx: Dict) -> bool:
        """Read true boolean."""
        return True

    def _read_float64(self, reader: Reader, _ctx: Dict) -> float:
        """Read 64-bit float (double)."""
        data = self._read_bytes(reader, 8)
        return struct.unpack("<d", data)[0]

    def _read_i8(self, reader: Reader, _ctx: Dict) -> int:
        """Read 8-bit signed integer."""
        data = self._read_bytes(reader, 1)
        return struct.unpack("<b", data)[0]

    def _read_i16(self, reader: Reader, _ctx: Dict) -> int:
        """Read 16-bit signed integer."""
        data = self._read_bytes(reader, 2)
        return struct.unpack("<h", data)[0]

    def _read_i32(self, reader: Reader, _ctx: Dict) -> int:
        """Read 32-bit signed integer."""
        data = self._read_bytes(reader, 4)
        return struct.unpack("<i", data)[0]

    def _read_i64(self, reader: Reader, _ctx: Dict) -> int:
        """Read 64-bit signed integer."""
        data = self._read_bytes(reader, 8)
        return struct.unpack("<q", data)[0]

    # ------------------------------------------------------------------
    # String readers
    # ------------------------------------------------------------------

    def _read_str_i1(self, reader: Reader, _ctx: Dict) -> bytes:
        """Read string with 8-bit length."""
        len_data = self._read_bytes(reader, 1)
        length = struct.unpack("<B", len_data)[0]  # Unsigned for length
        return self._read_bytes(reader, length)

    def _read_str_i2(self, reader: Reader, _ctx: Dict) -> bytes:
        """Read string with 16-bit length."""
        len_data = self._read_bytes(reader, 2)
        length = struct.unpack("<H", len_data)[0]  # Unsigned for length
        return self._read_bytes(reader, length)

    def _read_str_i4(self, reader: Reader, _ctx: Dict) -> bytes:
        """Read string with 32-bit length."""
        len_data = self._read_bytes(reader, 4)
        length = struct.unpack("<I", len_data)[0]  # Unsigned for length
        return self._read_bytes(reader, length)

    def _read_str_i8(self, reader: Reader, _ctx: Dict) -> bytes:
        """Read string with 64-bit length."""
        len_data = self._read_bytes(reader, 8)
        length = struct.unpack("<Q", len_data)[0]  # Unsigned for length
        return self._read_bytes(reader, length)

    # ------------------------------------------------------------------
    # Link readers
    # ------------------------------------------------------------------

    def _read_lnk_i1(self, reader: Reader, ctx: Dict) -> Any:
        """Read link with 8-bit signed ID."""
        data = self._read_bytes(reader, 1)
        link_id = struct.unpack("<b", data)[0]
        return self._resolve_link(link_id, ctx)

    def _read_lnk_i2(self, reader: Reader, ctx: Dict) -> Any:
        """Read link with 16-bit signed ID."""
        data = self._read_bytes(reader, 2)
        link_id = struct.unpack("<h", data)[0]
        return self._resolve_link(link_id, ctx)

    def _read_lnk_i4(self, reader: Reader, ctx: Dict) -> Any:
        """Read link with 32-bit signed ID."""
        data = self._read_bytes(reader, 4)
        link_id = struct.unpack("<i", data)[0]
        return self._resolve_link(link_id, ctx)

    def _read_lnk_i8(self, reader: Reader, ctx: Dict) -> Any:
        """Read link with 64-bit signed ID."""
        data = self._read_bytes(reader, 8)
        link_id = struct.unpack("<q", data)[0]
        return self._resolve_link(link_id, ctx)

    # ------------------------------------------------------------------
    # Table reader
    # ------------------------------------------------------------------

    def _read_table(self, reader: Reader, ctx: Dict) -> LuaTable:
        """
        Read a Lua table.

        Format: TABLE_START followed by key-value pairs,
        terminated by a NIL key.
        """
        table = LuaTable()
        seen_list = ctx["seen"]
        seen_list.append(table)  # Add to seen before reading contents (for cycles)

        while True:
            key = self._deserialize(reader, ctx)
            if key is None:
                # NIL key marks end of table
                break
            value = self._deserialize(reader, ctx)
            table[key] = value

        return table
