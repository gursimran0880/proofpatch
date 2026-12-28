from minicsv import parse_line

def test_doubled_quotes():
    assert parse_line('"say ""hi""",x') == ['say "hi"', "x"]

def test_quotes_and_commas_together():
    assert parse_line('"a,""b"",c"') == ['a,"b",c']

def test_empty_quoted():
    assert parse_line('"",a') == ["", "a"]
