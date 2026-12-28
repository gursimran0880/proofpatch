from meetings import overlap, parse


def conflicts(meetings: dict[str, tuple[str, str]]) -> list[tuple[str, str]]:
    """Pairs of names that overlap, in order of start time."""
    names = sorted(meetings, key=lambda name: parse(meetings[name][0]))
    return [
        (a, b)
        for i, a in enumerate(names)
        for b in names[i + 1 :]
        if overlap(meetings[a], meetings[b])
    ]
