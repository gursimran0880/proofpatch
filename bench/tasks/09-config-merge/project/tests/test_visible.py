from settings.loader import load

def test_nested_merge():
    assert load({"theme": {"color": "red"}})["theme"] == {"color": "red", "size": 12}

def test_defaults_are_untouched():
    load({"debug": True})
    assert load({})["debug"] is False
