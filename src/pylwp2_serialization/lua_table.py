from collections.abc import MutableMapping


class LuaTable(MutableMapping):
    """
    A mutable mapping that mimics Lua table behavior.

    - Keys can be any hashable type (including other LuaTable instances).
    - Equality and hashing are based on object identity (like in Lua).
    - Preserves insertion order (like Python dict since 3.7).
    """

    def __init__(self, *args, **kwargs):
        self._dict = dict(*args, **kwargs)

    def __getitem__(self, key):
        return self._dict[key]

    def __setitem__(self, key, value):
        self._dict[key] = value

    def __delitem__(self, key):
        del self._dict[key]

    def __iter__(self):
        return iter(self._dict)

    def __len__(self):
        return len(self._dict)

    def __hash__(self):
        return id(self)

    def __eq__(self, other):
        return self is other

    def __repr__(self):
        return f"LuaTable({self._dict!r})"
