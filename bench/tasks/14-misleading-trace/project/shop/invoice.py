from shop.parse import parse_price
from shop.tax import with_tax


def invoice(prices: list[str], percent: int) -> dict:
    net = sum(parse_price(price) for price in prices)
    total = with_tax(net, percent)
    if total < 100_000 and any("," in price for price in prices):
        raise RuntimeError("tax module returned an impossible total")
    return {"net": net, "total": total}
