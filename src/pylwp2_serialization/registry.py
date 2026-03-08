# Port of the original Lua Registry class

class Registry:
    """Manages a bidirectional mapping between objects and integer IDs.
    Used to reference non-serializable objects (functions, etc.) in the binary format.
    """

    def __init__(self, initial_map: dict[int, object] | None = None):
        """
        Args:
            initial_map: Optional dict of {id: object} to pre-populate the registry.
                         All IDs must be non-negative integers.
        Raises:
            ValueError: If any key in initial_map is not a non-negative integer.
        """
        self._obj_to_id = {}   # object -> id
        self._id_to_obj = {}   # id -> object
        self._next_id = 0

        if initial_map:
            for id_val, obj in initial_map.items():
                if not isinstance(id_val, int) or id_val < 0:
                    raise ValueError(f"Registry ID must be a non-negative integer, got {id_val}")
                self._obj_to_id[obj] = id_val
                self._id_to_obj[id_val] = obj
                if id_val >= self._next_id:
                    self._next_id = id_val + 1

    def register(self, obj) -> int | None:
        """Register an object and return its (new or existing) ID.
        If obj is None, returns None (as in Lua).
        """
        if obj is None:
            return None
        # If already registered, return existing ID
        if obj in self._obj_to_id:
            return self._obj_to_id[obj]
        # Assign new ID
        id_val = self._next_id
        self._next_id += 1
        self._obj_to_id[obj] = id_val
        self._id_to_obj[id_val] = obj
        return id_val

    def unregister(self, obj) -> None:
        """Remove an object from the registry."""
        id_val = self._obj_to_id.get(obj)
        if id_val is not None:
            del self._id_to_obj[id_val]
            del self._obj_to_id[obj]

    def get_id(self, obj):
        """Return the ID of a registered object, or None if not registered."""
        if obj is None:
            return None
        return self._obj_to_id.get(obj)

    def get_obj(self, id_val: int):
        """Return the object associated with the given ID, or None if not found."""
        return self._id_to_obj.get(id_val)

    def clear(self) -> None:
        """Remove all entries from the registry."""
        self._obj_to_id.clear()
        self._id_to_obj.clear()
        self._next_id = 0
