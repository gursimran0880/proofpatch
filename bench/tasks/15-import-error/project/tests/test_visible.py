import pytest
from geo.shapes import circle_area, ring_area

def test_circle():
    assert circle_area(2) == pytest.approx(12.566, abs=0.001)

def test_ring():
    assert ring_area(1, 2) == pytest.approx(9.425, abs=0.001)
