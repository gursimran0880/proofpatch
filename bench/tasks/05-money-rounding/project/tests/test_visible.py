from split import split_bill

def test_even():
    assert split_bill(900, 3) == [300, 300, 300]

def test_uneven():
    assert split_bill(1000, 3) == [334, 333, 333]
