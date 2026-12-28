from rates import RateTable


def convert(table: RateTable, amount: float, source: str, target: str) -> float:
    if source == target:
        return amount
    return round(amount * table.rate(source, target), 2)
