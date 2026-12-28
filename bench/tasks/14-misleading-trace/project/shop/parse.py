def parse_price(text: str) -> int:
    """Turn a price such as '$1,234.50' into cents."""
    cleaned = text.strip().lstrip("$")
    whole, _, cents = cleaned.partition(".")
    return int(whole.split(",")[0]) * 100 + int(cents or 0)
