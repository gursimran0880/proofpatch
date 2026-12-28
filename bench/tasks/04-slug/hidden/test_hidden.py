import pytest
from slug import slugify

@pytest.mark.parametrize("title,slug", [("  A  ", "a"), ("--x--", "x"), ("a & b & c", "a-b-c"), ("!!!", ""), ("v1.2", "v1-2")])
def test_more(title, slug):
    assert slugify(title) == slug
