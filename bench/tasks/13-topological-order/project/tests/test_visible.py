from build.plan import plan

def test_chain():
    assert plan({"app": ["lib"], "lib": ["core"]}) == "core -> lib -> app"

def test_cycle():
    assert plan({"a": ["b"], "b": ["a"]}) == "impossible"
