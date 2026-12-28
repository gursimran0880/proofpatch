import pytest
from pager import page_count

@pytest.mark.parametrize("items,per_page,pages", [(0, 5, 0), (1, 5, 1), (5, 5, 1), (6, 5, 2), (100, 1, 100), (7, 7, 1)])
def test_counts(items, per_page, pages):
    assert page_count(items, per_page) == pages
