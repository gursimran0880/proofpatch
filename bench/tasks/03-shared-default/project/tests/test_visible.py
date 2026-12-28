from tags import Note

def test_tag():
    note = Note("a", ["x"])
    note.tag("y")
    assert note.tags == ["x", "y"]

def test_notes_do_not_share_tags():
    first, second = Note("a"), Note("b")
    first.tag("home")
    assert second.tags == []
