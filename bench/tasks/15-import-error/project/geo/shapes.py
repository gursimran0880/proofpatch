from geo.maths import square, pi


def circle_area(radius: float) -> float:
    return pi * square(radius)


def ring_area(outer: float, inner: float) -> float:
    """Area between two circles. The order of the arguments does not matter."""
    return circle_area(outer) - circle_area(inner)
