import pytest
from inventory import Inventory, OutOfStock

def test_three_items_and_unknown():
    inventory = Inventory({"a": 1, "b": 1, "c": 0})
    for order in ({"a": 1, "b": 1, "c": 1}, {"a": 1, "zzz": 1}):
        with pytest.raises(OutOfStock) as caught:
            inventory.reserve(order)
        assert inventory.stock == {"a": 1, "b": 1, "c": 0}
    assert caught.value.args == ("zzz",)
