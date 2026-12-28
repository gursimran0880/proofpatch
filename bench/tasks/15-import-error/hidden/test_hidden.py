import math
import pytest
from geo.maths import squared
from geo.shapes import ring_area

def test_ring_both_ways():
    assert ring_area(3, 1) == pytest.approx(8 * math.pi)
    assert ring_area(1, 3) == pytest.approx(8 * math.pi)
    assert ring_area(2, 2) == 0

def test_public_name_is_kept():
    assert squared(3) == 9
