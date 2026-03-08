# LWP-Serialization v2.4 protocol constants (ported from Lua)

# 0x00: NIL and Table Terminator
NIL = 0x00

# 0x01 - 0x0F: Specials & Fixed types
FALSE = 0x01
TRUE = 0x02
FLOAT64 = 0x03

I8 = 0x04
I16 = 0x05
I32 = 0x06
I64 = 0x07

STR_I1 = 0x08   # string with int8 length (though length is non-negative, using signed for consistency)
STR_I2 = 0x09   # string with int16 length
STR_I4 = 0x0A   # string with int32 length
STR_I8 = 0x0B   # string with int64 length

LNK_I1 = 0x0C   # link with int8 ID (positive: registry, negative: session)
LNK_I2 = 0x0D
LNK_I4 = 0x0E
LNK_I8 = 0x0F

# Range Starts (Aligned to 16-byte boundaries where possible)
SMALL_STR_START = 0x10  # 0x10..0x4F (64 values) -> length 0..63
SMALL_LNK_START = 0x50  # 0x50..0x8F (64 values) -> registry ID 0..63
SMALL_INT_START = 0x90  # 0x90..0xFE (111 values) -> integer value 0..110

# 0xFF: Table Start Marker (Anchor)
TABLE_START = 0xFF

# Limits
MAX_SMALL_STR = 63
MAX_SMALL_LNK = 63
MAX_SMALL_INT = 110
