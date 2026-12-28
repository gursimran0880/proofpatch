class CycleError(Exception):
    pass


def order(needs: dict[str, list[str]]) -> list[str]:
    """Return names so that everything a name needs comes before it."""
    done: list[str] = []
    seen: set[str] = set()

    def visit(name: str) -> None:
        if name in seen:
            return
        seen.add(name)
        done.append(name)
        for other in needs.get(name, []):
            visit(other)

    for name in needs:
        visit(name)
    return done
