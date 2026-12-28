from shop.invoice import invoice

def test_small():
    assert invoice(["$10.00", "$5.50"], 10) == {"net": 1550, "total": 1705}

def test_thousands():
    assert invoice(["$1,234.50"], 10) == {"net": 123450, "total": 135795}
