import copy
from settings.defaults import DEFAULTS
from settings.loader import load, merge

def test_nested_defaults_are_untouched():
    before = copy.deepcopy(DEFAULTS)
    load({"theme": {"size": 99}, "debug": True})
    assert DEFAULTS == before

def test_changing_a_result_does_not_change_defaults():
    load({})["theme"]["color"] = "pink"
    assert load({})["theme"]["color"] == "blue"

def test_deep():
    assert merge({"a": {"b": {"c": 1}}}, {"a": {"b": {"d": 2}}}) == {"a": {"b": {"c": 1, "d": 2}}}
