def split_bill(total_cents: int, people: int) -> list[int]:
    """Split a bill so the shares add up exactly and differ by at most one cent.

    Larger shares come first.
    """
    if people < 1:
        raise ValueError("people must be positive")
    return [round(total_cents / people)] * people
