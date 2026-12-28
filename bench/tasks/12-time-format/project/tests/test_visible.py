from clock import format_duration

def test_short():
    assert format_duration(65) == "1:05"

def test_hours():
    assert format_duration(3661) == "1:01:01"

def test_rounds_up_to_a_minute():
    assert format_duration(59.7) == "1:00"
