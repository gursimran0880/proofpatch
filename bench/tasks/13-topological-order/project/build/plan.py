from build.graph import CycleError, order


def plan(needs: dict[str, list[str]]) -> str:
    try:
        return " -> ".join(order(needs))
    except CycleError:
        return "impossible"
