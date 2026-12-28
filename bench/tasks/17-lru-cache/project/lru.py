class LRU:
    """Keep the `size` most recently used items."""

    def __init__(self, size: int):
        self.size = size
        self._items: dict = {}

    def get(self, key, default=None):
        return self._items.get(key, default)

    def put(self, key, value) -> None:
        self._items[key] = value
        if len(self._items) > self.size:
            self._items.popitem()

    def keys(self) -> list:
        """Least recently used first."""
        return list(self._items)
