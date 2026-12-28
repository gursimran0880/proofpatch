from minicsv import parse_line

def test_plain():
    assert parse_line("a,b,c") == ["a", "b", "c"]

def test_comma_in_quotes():
    assert parse_line('a,"b,c",d') == ["a", "b,c", "d"]

def test_empty_fields():
    assert parse_line(",") == ["", ""]
