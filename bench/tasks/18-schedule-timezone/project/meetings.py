from datetime import datetime


def parse(text: str) -> datetime:
    """Read an ISO time such as 2026-03-01T09:00+02:00."""
    return datetime.fromisoformat(text).replace(tzinfo=None)


def overlap(first: tuple[str, str], second: tuple[str, str]) -> bool:
    """True if two meetings share any time. Meetings that only touch do not overlap."""
    return parse(first[0]) < parse(second[1]) and parse(second[0]) < parse(first[1])
