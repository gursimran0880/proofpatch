from agenda import conflicts

def test_same_zone():
    assert conflicts({"a": ("2026-03-01T09:00+00:00", "2026-03-01T10:00+00:00"),
                      "b": ("2026-03-01T09:30+00:00", "2026-03-01T11:00+00:00")}) == [("a", "b")]

def test_different_zones():
    assert conflicts({"a": ("2026-03-01T09:00+00:00", "2026-03-01T10:00+00:00"),
                      "b": ("2026-03-01T09:00+02:00", "2026-03-01T10:00+02:00")}) == []
