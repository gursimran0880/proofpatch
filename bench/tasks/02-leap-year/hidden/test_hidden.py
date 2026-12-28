from dates import is_leap

def test_against_the_standard_library():
    import calendar
    assert [y for y in range(1600, 2501) if is_leap(y)] == [y for y in range(1600, 2501) if calendar.isleap(y)]
