from rates import RateTable

def test_still_cached_for_each_pair():
    calls = []
    table = RateTable(lambda s, t: calls.append((s, t)) or len(calls))
    assert [table.rate("A", "B"), table.rate("A", "C"), table.rate("A", "B"), table.rate("B", "A")] == [1, 2, 1, 3]
    assert calls == [("A", "B"), ("A", "C"), ("B", "A")]
