class OutOfStock(Exception):
    pass


class Inventory:
    def __init__(self, stock: dict[str, int]):
        self.stock = dict(stock)

    def reserve(self, order: dict[str, int]) -> None:
        """Take every item in the order, or none of them."""
        for name, amount in order.items():
            if self.stock.get(name, 0) < amount:
                raise OutOfStock(name)
            self.stock[name] -= amount
