import pytest
from inventory import Inventory, OutOfStock

def test_reserve():
    inventory = Inventory({"pen": 5, "cup": 2})
    inventory.reserve({"pen": 2, "cup": 2})
    assert inventory.stock == {"pen": 3, "cup": 0}

def test_failed_order_takes_nothing():
    inventory = Inventory({"pen": 5, "cup": 1})
    with pytest.raises(OutOfStock):
        inventory.reserve({"pen": 2, "cup": 2})
    assert inventory.stock == {"pen": 5, "cup": 1}
