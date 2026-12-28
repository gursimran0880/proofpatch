from intervals import merge

def test_one_inside_another():
    assert merge([(1, 10), (2, 3)]) == [(1, 10)]

def test_chain():
    assert merge([(1, 5), (2, 3), (4, 8), (8, 9)]) == [(1, 9)]
