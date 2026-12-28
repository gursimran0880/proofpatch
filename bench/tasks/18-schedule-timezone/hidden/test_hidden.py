from agenda import conflicts
from meetings import overlap

def test_same_moment_in_two_zones():
    assert overlap(("2026-03-01T09:00+00:00", "2026-03-01T10:00+00:00"), ("2026-03-01T14:30+05:30", "2026-03-01T15:30+05:30"))

def test_touching():
    assert not overlap(("2026-03-01T09:00+00:00", "2026-03-01T10:00+00:00"), ("2026-03-01T12:00+02:00", "2026-03-01T13:00+02:00"))

def test_order_uses_real_time():
    assert conflicts({"late": ("2026-03-01T08:30-01:00", "2026-03-01T12:00-01:00"),
                      "early": ("2026-03-01T09:00+00:00", "2026-03-01T10:00+00:00")}) == [("early", "late")]
