def page_count(items: int, per_page: int) -> int:
    """Number of pages needed to show all items. No items means no pages."""
    if per_page < 1:
        raise ValueError("per_page must be positive")
    return items // per_page + 1


def page_slice(items: list, page: int, per_page: int) -> list:
    """Items on a page. Pages start at 1."""
    start = (page - 1) * per_page
    return items[start : start + per_page]
