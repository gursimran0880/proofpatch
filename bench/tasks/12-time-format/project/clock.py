def format_duration(seconds: float) -> str:
    """Format as M:SS, or H:MM:SS from one hour. Rounds to the nearest second."""
    minutes, rest = divmod(seconds, 60)
    hours, minutes = divmod(int(minutes), 60)
    if hours:
        return f"{hours}:{minutes:02d}:{round(rest):02d}"
    return f"{minutes}:{round(rest):02d}"
