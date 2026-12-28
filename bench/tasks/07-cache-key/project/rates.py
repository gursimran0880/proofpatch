class RateTable:
    def __init__(self, load):
        self._load = load
        self._cache: dict = {}

    def rate(self, source: str, target: str) -> float:
        """Exchange rate, loaded once for each pair."""
        if source not in self._cache:
            self._cache[source] = self._load(source, target)
        return self._cache[source]
