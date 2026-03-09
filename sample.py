"""
Sample usage of pylwp2-serialization library.
Ported from Lua original sample:
https://github.com/dsabdrashitov/lwp-serialization/blob/master/sample.lua
"""

from pylwp2_serialization import (
    Codec,
    Registry,
    SerializationError,
    ProtocolError,
    TransportError,
    LuaTable,
)


def main():
    # 1. Create a registry and register a predefined table
    reg = Registry()
    config = LuaTable({
        b"version": b"1.0",
        b"api": b"stable"
    })
    reg.register(config)

    # 2. Initialize the codec with the shared registry
    codec = Codec(reg)

    # 3. Create a complex data structure with a cyclic reference
    # and an object already present in the registry
    data = LuaTable({
        b"title": b"Main",
        b"ref_to_config": config,
        b"sub": LuaTable()
    })
    data[b"sub"][b"parent"] = data  # Cyclic reference

    # 4. Serialization (Encoding)
    # Returns: bytes object
    try:
        bytes_data = codec.encode(data)
        print(f"Encoded size: {len(bytes_data)} bytes")
    except SerializationError as e:
        print(f"Serialization failed: {e}")
        return

    # 5. Deserialization (Decoding)
    # Returns: object
    try:
        decoded = codec.decode(bytes_data)
    except SerializationError as e:
        print(f"Deserialization failed: {e}")
        return

    # 6. Verification
    # Ensure the registry link is preserved and points to the same object
    assert decoded[b"ref_to_config"] is config, "Registry reference mismatch"

    # Ensure the cyclic reference is correctly restored
    assert decoded[b"sub"][b"parent"] is decoded, "Cyclic reference mismatch"

    # Check standard data integrity
    assert decoded[b"title"] == b"Main", "String data mismatch"

    print("Test passed successfully!")

    # 7. Error Handling Example
    print("\nError handling example:")
    corrupted_bytes = bytes_data[:-10]  # Simulate truncated data

    try:
        codec.decode(corrupted_bytes)
    except TransportError as e:
        print("TransportError caught (expected for truncated data):")
        print(f"-> {e}")
    except SerializationError as e:
        print(f"Other serialization error (unexpected): {e}")
    except Exception as e:
        print(f"Unknown error (unexpected): {e}")


if __name__ == "__main__":
    main()
