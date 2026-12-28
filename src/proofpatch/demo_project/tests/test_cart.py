import pytest

from shop.cart import Cart


def make_cart() -> Cart:
    cart = Cart()
    cart.add("pen", 250, quantity=2)
    cart.add("book", 1500)
    return cart


def test_total_without_discount():
    assert make_cart().total() == 2000


def test_total_with_discount():
    assert make_cart().total(percent=10) == 1800


def test_quantity_must_be_positive():
    with pytest.raises(ValueError):
        Cart().add("pen", 250, quantity=0)
