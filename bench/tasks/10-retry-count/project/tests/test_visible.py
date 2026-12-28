import pytest
from retry import retry

def failing(times):
    state = {"calls": 0}
    def action():
        state["calls"] += 1
        if state["calls"] <= times:
            raise OSError(state["calls"])
        return state["calls"]
    return action, state

def test_succeeds_on_last_attempt():
    action, _ = failing(2)
    assert retry(action, 3) == 3

def test_gives_up():
    action, state = failing(9)
    with pytest.raises(OSError):
        retry(action, 3)
    assert state["calls"] == 3
