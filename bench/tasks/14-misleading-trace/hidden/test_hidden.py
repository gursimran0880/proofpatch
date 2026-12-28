import pytest
from shop.parse import parse_price

@pytest.mark.parametrize("text,cents", [("$1,000", 100000), ("2,345,678.09", 234567809), (" $7 ", 700), ("0.99", 99), ("$3.5", 350)])
def test_prices(text, cents):
    assert parse_price(text) == cents
