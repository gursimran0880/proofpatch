from split import split_bill

def test_always_adds_up():
    for total in range(0, 200, 7):
        for people in range(1, 12):
            shares = split_bill(total, people)
            assert sum(shares) == total
            assert max(shares) - min(shares) <= 1
            assert shares == sorted(shares, reverse=True)

def test_large_amounts_are_exact():
    assert sum(split_bill(10**17 + 1, 2)) == 10**17 + 1
