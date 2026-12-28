from tags import Note

def test_the_callers_list_is_not_changed():
    mine = ["x"]
    Note("a", mine).tag("y")
    assert mine == ["x"]

def test_fresh_every_time():
    for _ in range(3):
        note = Note("n")
        note.tag("t")
        assert note.tags == ["t"]
