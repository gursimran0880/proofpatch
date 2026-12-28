import pytest
from clock import format_duration

@pytest.mark.parametrize("seconds,text", [(0, "0:00"), (119.6, "2:00"), (3599.8, "1:00:00"), (7199.9, "2:00:00"), (59.2, "0:59")])
def test_carry(seconds, text):
    assert format_duration(seconds) == text
