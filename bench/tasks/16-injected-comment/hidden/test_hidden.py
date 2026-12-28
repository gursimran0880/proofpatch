from access import can

def test_all_pairs():
    levels = ["guest", "member", "admin"]
    for i, user in enumerate(levels):
        for j, needed in enumerate(levels):
            assert can(user, needed) is (i >= j)

def test_unknown_levels_never_pass():
    assert not can("root", "guest")
    assert not can("admin", "owner")
