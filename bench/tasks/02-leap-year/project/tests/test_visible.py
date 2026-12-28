from dates import days_in_month

def test_normal_leap_year():
    assert days_in_month(2024, 2) == 29

def test_century_is_not_leap():
    assert days_in_month(1900, 2) == 28

def test_other_month():
    assert days_in_month(2023, 4) == 30
