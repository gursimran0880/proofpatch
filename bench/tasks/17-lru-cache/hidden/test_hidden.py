from lru import LRU

def test_updating_counts_as_use():
    cache = LRU(2)
    cache.put("a", 1)
    cache.put("b", 2)
    cache.put("a", 9)
    cache.put("c", 3)
    assert cache.keys() == ["a", "c"]
    assert cache.get("a") == 9

def test_missing_and_none():
    cache = LRU(1)
    assert cache.get("x", 5) == 5
    cache.put("n", None)
    assert cache.get("n", 5) is None
    assert cache.keys() == ["n"]
