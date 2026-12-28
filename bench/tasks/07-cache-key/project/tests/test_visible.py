from convert import convert
from rates import RateTable

RATES = {("EUR", "USD"): 1.1, ("EUR", "GBP"): 0.8}

def test_two_targets():
    table = RateTable(lambda s, t: RATES[s, t])
    assert convert(table, 10, "EUR", "USD") == 11.0
    assert convert(table, 10, "EUR", "GBP") == 8.0

def test_same_currency():
    assert convert(RateTable(None), 5, "EUR", "EUR") == 5
