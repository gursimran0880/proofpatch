def percent_off(price_cents: int, percent: int) -> int:
    """Return the price after a discount, in cents."""
    if not 0 <= percent <= 100:
        raise ValueError("percent must be between 0 and 100")
    return price_cents - percent
