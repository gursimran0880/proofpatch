from pager import page_count, page_slice

def test_partial_last_page():
    assert page_count(11, 5) == 3

def test_exact_fit():
    assert page_count(10, 5) == 2

def test_slice():
    assert page_slice([1, 2, 3, 4, 5], 2, 2) == [3, 4]
