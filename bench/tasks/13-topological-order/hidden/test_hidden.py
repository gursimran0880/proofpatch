import pytest
from build.graph import CycleError, order

def test_diamond():
    result = order({"app": ["x", "y"], "x": ["core"], "y": ["core"]})
    assert sorted(result) == ["app", "core", "x", "y"]
    assert result.index("core") < min(result.index("x"), result.index("y"))
    assert result[-1] == "app"

def test_self_and_long_cycles():
    for needs in ({"a": ["a"]}, {"a": ["b"], "b": ["c"], "c": ["a"]}, {"s": ["a"], "a": ["b"], "b": ["a"]}):
        with pytest.raises(CycleError):
            order(needs)
