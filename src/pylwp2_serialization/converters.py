"""Internal type converters between Python and Lua representations."""

import types
from typing import Any, Type, Union, get_origin, get_args
from .lua_table import LuaTable


class ConversionError(Exception):
    """Raised when type conversion fails."""
    pass


def _convert_to_lua(obj: Any, encoding: str) -> Any:
    """
    Convert Python object to Lua representation.

    This is an internal function used by @lwp_object decorator.

    Args:
        obj: Python object to convert
        encoding: Encoding to use for string conversion (must be provided)

    Returns:
        Object in Lua representation suitable for serialization

    Raises:
        ConversionError: if conversion is not possible
    """
    if obj is None:
        return None

    # Primitive types
    if isinstance(obj, (int, float, bool)):
        return obj

    # String → bytes
    if isinstance(obj, str):
        return obj.encode(encoding)

    # List → LuaTable (1-based indices)
    if isinstance(obj, list):
        table = LuaTable()
        for i, item in enumerate(obj, start=1):
            table[i] = _convert_to_lua(item, encoding)
        return table

    # Dict → LuaTable
    if isinstance(obj, dict):
        table = LuaTable()
        for k, v in obj.items():
            table[_convert_to_lua(k, encoding)] = _convert_to_lua(v, encoding)
        return table

    # Objects with to_lua method (from @lwp_object decorator)
    if hasattr(obj, 'to_lua') and callable(obj.to_lua):
        return obj.to_lua(_encoding=encoding)

    # For other objects (callables, etc.), return as is
    # They will be handled by registry during serialization
    return obj


def _convert_from_lua(lua_obj: Any, target_type: Type, encoding: str) -> Any:
    """
    Convert Lua representation to Python object of target_type.

    This is an internal function used by @lwp_object decorator.

    Args:
        lua_obj: Object in Lua representation (from deserializer)
        target_type: Expected Python type (can be generic like list[User])
        encoding: Encoding to use for string conversion (must be provided)

    Returns:
        Converted Python object

    Raises:
        ConversionError: if conversion is not possible
    """

    if lua_obj is None:
        return None

    if target_type is Any:
        # For Any, we just return the object as-is
        return lua_obj

    # Get origin and args for generic types
    origin = get_origin(target_type)
    args = get_args(target_type)

    if origin in (Union, types.UnionType):
        for possible_type in args:
            try:
                return _convert_from_lua(lua_obj, possible_type, encoding)
            except (ConversionError, TypeError, ValueError):
                continue
        raise ConversionError(f"Value {lua_obj} fits no type in {target_type}")

    # Handle None target type (should not happen, but for safety)
    if target_type is type(None):
        if lua_obj is None:
            return None
        raise ConversionError(f"Cannot convert {type(lua_obj)} to None")

    # Primitive types
    if target_type is int:
        if isinstance(lua_obj, int):
            return lua_obj
        raise ConversionError(f"Cannot convert {type(lua_obj)} to int")

    if target_type is float:
        if isinstance(lua_obj, (int, float)):
            return float(lua_obj)
        raise ConversionError(f"Cannot convert {type(lua_obj)} to float")

    if target_type is bool:
        if isinstance(lua_obj, bool):
            return lua_obj
        raise ConversionError(f"Cannot convert {type(lua_obj)} to bool")

    if target_type is str:
        if isinstance(lua_obj, bytes):
            return lua_obj.decode(encoding)
        raise ConversionError(f"Cannot convert {type(lua_obj)} to str")

    # List[T]
    if origin is list or target_type is list:
        if not isinstance(lua_obj, LuaTable):
            raise ConversionError(f"Expected LuaTable for list, got {type(lua_obj)}")

        inner_type = args[0] if args else Any

        result = []
        i = 1
        while i in lua_obj:
            result.append(_convert_from_lua(lua_obj[i], inner_type, encoding))
            i += 1
        return result

    # Dict[K, V]
    if origin is dict or target_type is dict:
        if not isinstance(lua_obj, LuaTable):
            raise ConversionError(f"Expected LuaTable for dict, got {type(lua_obj)}")

        key_type = args[0] if args else Any
        value_type = args[1] if args else Any

        result = {}
        for k, v in lua_obj.items():
            python_key = _convert_from_lua(k, key_type, encoding)
            python_value = _convert_from_lua(v, value_type, encoding)
            result[python_key] = python_value
        return result

    # Classes with from_lua classmethod (from @lwp_object decorator)
    if hasattr(target_type, 'from_lua') and callable(target_type.from_lua):
        return target_type.from_lua(lua_obj, _encoding=encoding)

    # If it's already the right type
    if isinstance(lua_obj, target_type):
        return lua_obj

    raise ConversionError(f"Cannot convert {type(lua_obj)} to {target_type}")
