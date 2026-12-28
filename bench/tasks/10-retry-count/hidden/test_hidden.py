import pytest
from retry import retry

def test_one_attempt():
    assert retry(lambda: "ok", 1) == "ok"

def test_error_and_callback():
    seen = []
    def action():
        raise KeyError(len(seen))
    with pytest.raises(KeyError) as caught:
        retry(action, 4, lambda number, error: seen.append(number))
    assert seen == [1, 2, 3, 4]
    assert caught.value.args == (3,)
