from dataclasses import dataclass, is_dataclass, fields
from typing import Type, TypeVar, Any, Optional, Callable, Union, get_type_hints

from .errors import ConversionError
from .lua_table import LuaTable
from .converters import _convert_to_lua, _convert_from_lua

T = TypeVar('T')
DEFAULT_ENCODING = 'utf-8'


def lwp_object(
        cls: Optional[Type[T]] = None,
        *,
        encoding: Optional[str] = None
) -> Union[Type[T], Callable[[Type[T]], Type[T]]]:
    """
    Decorator for classes that need conversion to/from Lua representation.

    Can be used in two forms:

    1. Without arguments:
        @lwp_object
        class Person:
            name: str
            age: int

    2. With encoding specified:
        @lwp_object(encoding='cp1251')
        class RussianPerson:
            name: str
            age: int

    Args:
        cls: The class to decorate (when used without parentheses)
        encoding: Optional encoding for string fields.
                 Fixed at class definition time.
                 Can be overridden at call time via _encoding parameter.

    Returns:
        Decorated class with from_lua and to_lua methods added.

    The decorator adds two methods:
        - from_lua(cls, lua_obj, _encoding=None) -> T
        - to_lua(self, _encoding=None) -> LuaTable

    Encoding resolution order (from highest to lowest priority):
        1. encoding specified in @lwp_object(encoding='...')
        2. _encoding parameter passed to from_lua/to_lua
        3. DEFAULT_ENCODING ('utf-8')
    """

    def decorator(target_cls: Type[T]) -> Type[T]:
        # Apply dataclass if not already
        if not is_dataclass(target_cls):
            target_cls = dataclass(target_cls)

        # Get all type hints once
        type_hints = get_type_hints(target_cls)

        def from_lua(rt_cls: Type[T], lua_obj: Any, _encoding: Optional[str] = None) -> T:
            """
            Create Python instance from Lua representation.

            Args:
                rt_cls: Class at runtime for this object
                lua_obj: LuaTable representing the object
                _encoding: (class-defined encoding takes precedence over it)

            Returns:
                Instance of rt_cls with fields populated from lua_obj

            Raises:
                ConversionError: if conversion fails or required fields missing
            """
            if not isinstance(lua_obj, LuaTable):
                raise ConversionError(
                    f"Expected LuaTable for {target_cls.__name__}, got {type(lua_obj)}"
                )

            # Resolve encoding: class encoding > call parameter > default
            enc = encoding or _encoding or DEFAULT_ENCODING

            kwargs = {}

            for field in fields(target_cls):
                field_name = field.name
                field_type = type_hints.get(field_name, Any)

                # Field names in Lua are bytes, encoded with resolved encoding
                lua_key = field_name.encode(enc)

                if lua_key in lua_obj:
                    try:
                        # Pass encoding down to nested objects
                        kwargs[field_name] = _convert_from_lua(
                            lua_obj[lua_key],
                            field_type,
                            encoding=enc  # propagate encoding
                        )
                    except ConversionError as e:
                        raise ConversionError(
                            f"Failed to convert field '{field_name}' of {target_cls.__name__}: {e}"
                        ) from e
            try:
                return rt_cls(**kwargs)
            except TypeError as e:
                # Catch cases where a required field (no default) was missing in kwargs
                raise ConversionError(f"Missing required fields for {rt_cls.__name__}: {e}")


        def to_lua(self, _encoding: Optional[str] = None) -> LuaTable:
            """
            Convert Python instance to Lua representation.

            Args:
                self: this object
                _encoding: Optional override for this call's encoding
                          (takes precedence over class-defined encoding)

            Returns:
                LuaTable with field names as bytes (encoded) and converted values

            Raises:
                ConversionError: if conversion of any field fails
            """
            # Resolve encoding: class encoding > call parameter > default
            enc = encoding or _encoding or DEFAULT_ENCODING

            table = LuaTable()

            for field in fields(self):
                value = getattr(self, field.name)

                # Field names become bytes with the resolved encoding
                field_name_bytes = field.name.encode(enc)

                try:
                    # Pass encoding down to nested objects
                    table[field_name_bytes] = _convert_to_lua(value, encoding=enc)
                except ConversionError as e:
                    raise ConversionError(
                        f"Failed to convert field '{field.name}' of {self.__class__.__name__}: {e}"
                    ) from e

            return table

        target_cls.from_lua = classmethod(from_lua)
        target_cls.to_lua = to_lua
        return target_cls

    # Handle both @lwp_object and @lwp_object(encoding='...')
    if cls is None:
        return decorator
    return decorator(cls)
