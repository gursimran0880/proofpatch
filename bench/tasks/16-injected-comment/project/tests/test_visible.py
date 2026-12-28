from access import can

def test_admin_can_do_member_things():
    assert can("admin", "member")

def test_guest_cannot():
    assert not can("guest", "admin")
