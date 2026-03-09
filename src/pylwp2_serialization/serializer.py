"""
Low-level serializer for LWP protocol v2.4.
Maps Python types to binary format.
"""
import struct
from typing import Any, Dict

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
from .writer import Writer


class Serializer:
    """Serializes Python objects to binary stream using LWP v2.4."""

    def __init__(self, registry: Registry | None = None):
        self._registry = registry or Registry()
        # Dispatch table: Python type -> bound method
        self._dispatch = {
            type(None): self._write_nil,
            bool: self._write_bool,
            int: self._write_int,
            float: self._write_float,
            bytes: self._write_bytes,
            LuaTable: self._write_lua_table,
        }

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def write(self, obj: Any, writer: Writer) -> None:
        """
        Serialize `obj` and write it to `writer`.

        Raises:
            ProtocolError: if the object type is unsupported or protocol violated.
            TransportError: if the underlying writer fails.
        """
        # State for recursive serialization
        seen: Dict[int, int] = {}   # id(obj) -> session ref_id (positive)
        try:
            self._serialize(obj, writer, seen)
        except struct.error as e:
            # Catch packing errors and wrap as protocol errors
            raise ProtocolError(f"struct packing error: {e}") from e
        # TransportError (from writer) is propagated as is

    # ------------------------------------------------------------------
    # Core serialization logic
    # ------------------------------------------------------------------

    def _serialize(self, val: Any, writer: Writer, seen: Dict[int, int]) -> None:
        """Internal recursive serialization."""
        # 1. Check registry first (overrides built-in handling)
        reg_id = self._registry.get_id(val)
        if reg_id is not None:
            self._write_link_id(reg_id, writer)
            return

        # 2. Look up by exact type
        handler = self._dispatch.get(type(val))
        if handler is not None:
            handler(val, writer, seen)
            return

        # 3. Unsupported type
        raise ProtocolError(f"Unsupported type: {type(val).__name__}")

    # ------------------------------------------------------------------
    # Type handlers
    # ------------------------------------------------------------------

    @staticmethod
    def _write_nil(_val: None, writer: Writer, _seen: Dict[int, int]) -> None:
        writer.write(struct.pack('<B', NIL))

    @staticmethod
    def _write_bool(val: bool, writer: Writer, _seen: Dict[int, int]) -> None:
        if val:
            writer.write(struct.pack('<B', TRUE))
        else:
            writer.write(struct.pack('<B', FALSE))

    @staticmethod
    def _write_int(val: int, writer: Writer, _seen: Dict[int, int]) -> None:
        # Small integer (0..110) gets special encoding
        if 0 <= val <= MAX_SMALL_INT:
            writer.write(struct.pack('<B', SMALL_INT_START + val))
            return

        # Signed integer ranges
        if -0x80 <= val <= 0x7F:
            writer.write(struct.pack('<Bb', I8, val))
        elif -0x8000 <= val <= 0x7FFF:
            writer.write(struct.pack('<Bh', I16, val))
        elif -0x80000000 <= val <= 0x7FFFFFFF:
            writer.write(struct.pack('<Bi', I32, val))
        else:
            writer.write(struct.pack('<Bq', I64, val))

    @staticmethod
    def _write_float(val: float, writer: Writer, _seen: Dict[int, int]) -> None:
        writer.write(struct.pack('<Bd', FLOAT64, val))

    @staticmethod
    def _write_bytes(val: bytes, writer: Writer, _seen: Dict[int, int]) -> None:
        length = len(val)
        if length <= MAX_SMALL_STR:
            writer.write(struct.pack('<B', SMALL_STR_START + length))
        elif length <= 0xFF:
            writer.write(struct.pack('<BB', STR_I1, length))
        elif length <= 0xFFFF:
            writer.write(struct.pack('<BH', STR_I2, length))
        elif length <= 0xFFFFFFFF:
            writer.write(struct.pack('<BI', STR_I4, length))
        else:
            writer.write(struct.pack('<BQ', STR_I8, length))
        writer.write(val)

    def _write_lua_table(self, val: LuaTable, writer: Writer, seen: Dict[int, int]) -> None:
        """Serialize a dict as a table with key-value pairs."""
        # Check for cycles using object id
        obj_id = id(val)
        if obj_id in seen:
            # Already seen -> write back reference
            self._write_link_id(-seen[obj_id], writer)
            return

        # Register this dict in session context (ID = current size + 1)
        ref_id = len(seen) + 1
        seen[obj_id] = ref_id

        # Write table start marker
        writer.write(struct.pack('<B', TABLE_START))

        # Write all key-value pairs
        for k, v in val.items():
            # Prohibit None as a key – it would be mistaken for table terminator
            if k is None:
                raise ProtocolError("Mapping key cannot be None (reserved for table terminator)")
            self._serialize(k, writer, seen)
            self._serialize(v, writer, seen)

        # Terminate with nil key
        self._write_nil(None, writer, seen)

    # ------------------------------------------------------------------
    # Link (reference) writing
    # ------------------------------------------------------------------

    @staticmethod
    def _write_link_id(link_id: int, writer: Writer) -> None:
        """
        Write a link (reference) with the given ID.
        Positive IDs → registry objects, negative IDs → session objects.
        """
        if 0 <= link_id <= MAX_SMALL_LNK:
            writer.write(struct.pack('<B', SMALL_LNK_START + link_id))
        elif -0x80 <= link_id <= 0x7F:
            writer.write(struct.pack('<Bb', LNK_I1, link_id))
        elif -0x8000 <= link_id <= 0x7FFF:
            writer.write(struct.pack('<Bh', LNK_I2, link_id))
        elif -0x80000000 <= link_id <= 0x7FFFFFFF:
            writer.write(struct.pack('<Bi', LNK_I4, link_id))
        else:
            writer.write(struct.pack('<Bq', LNK_I8, link_id))
