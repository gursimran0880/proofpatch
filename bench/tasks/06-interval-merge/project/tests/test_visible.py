from intervals import merge

def test_overlap():
    assert merge([(1, 4), (3, 6)]) == [(1, 6)]

def test_touching():
    assert merge([(1, 2), (2, 3)]) == [(1, 3)]

def test_apart():
    assert merge([(5, 6), (1, 2)]) == [(1, 2), (5, 6)]
