from shop.discounts import percent_off


class Cart:
    def __init__(self) -> None:
        self._lines: list[tuple[str, int, int]] = []

    def add(self, name: str, price_cents: int, quantity: int = 1) -> None:
        if quantity < 1:
            raise ValueError("quantity must be at least 1")
        self._lines.append((name, price_cents, quantity))

    def total(self, percent: int = 0) -> int:
        subtotal = sum(price * quantity for _, price, quantity in self._lines)
        return percent_off(subtotal, percent)
