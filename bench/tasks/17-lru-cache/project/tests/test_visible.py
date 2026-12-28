from lru import LRU

def filled():
    cache = LRU(2)
    cache.put("a", 1)
    cache.put("b", 2)
    return cache

def test_oldest_is_dropped():
    cache = filled()
    cache.put("c", 3)
    assert cache.keys() == ["b", "c"]

def test_get_counts_as_use():
    cache = filled()
    assert cache.get("a") == 1
    cache.put("c", 3)
    assert cache.keys() == ["a", "c"]
