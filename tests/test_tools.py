import pytest

from proofpatch.tools import TOOLS, Toolbox, ToolError

from .helpers import RecordingRunner, write_files


@pytest.fixture
def box(tmp_path):
    write_files(tmp_path, {"a.py": "x = 1\ny = 1\n", "pkg/b.py": "from a import x\n"})
    return Toolbox(tmp_path, RecordingRunner("boom", exit_code=3))


def use(box, name, **arguments):
    return box.execute(box.parse(name, arguments))


def test_read_whole_file_part_and_folder(box):
    assert use(box, "read_file", path="a.py") == "a.py, lines 1-2 of 2:\nx = 1\ny = 1"
    assert use(box, "read_file", path="a.py", start_line=2) == "a.py, lines 2-2 of 2:\ny = 1"
    assert "nothing at line 9" in use(box, "read_file", path="a.py", start_line=9)
    assert "pkg/b.py" in use(box, "read_file", path="pkg")


def test_long_files_are_cut_with_directions(tmp_path):
    write_files(tmp_path, {"long.py": "".join(f"line = {n}\n" for n in range(1, 101))})
    box = Toolbox(tmp_path, RecordingRunner(), output_chars=100)
    text = use(box, "read_file", path="long.py")
    assert text.startswith("long.py, lines 1-10 of 100:")
    assert text.endswith("[use start_line=11 to read on]")


def test_read_refuses_binary_huge_and_missing(box, tmp_path):
    (tmp_path / "bin.dat").write_bytes(b"\xff\xfe\x00")
    (tmp_path / "big.txt").write_bytes(b"a" * 400_001)
    for name, reason in [("bin.dat", "UTF-8"), ("big.txt", "larger"), ("no.py", "not a file")]:
        with pytest.raises(ToolError, match=reason):
            use(box, "read_file", path=name)


def test_search(box):
    assert use(box, "search", text="x") == "a.py:1: x = 1\npkg/b.py:1: from a import x"
    assert use(box, "search", text="x", path="pkg") == "pkg/b.py:1: from a import x"
    assert "no match" in use(box, "search", text="(a+)+$")


def test_edit_needs_exactly_one_match(box, tmp_path):
    with pytest.raises(ToolError, match="2 times"):
        use(box, "edit_file", path="a.py", old_text="= 1", new_text="= 2")
    with pytest.raises(ToolError, match="not found"):
        use(box, "edit_file", path="a.py", old_text="z", new_text="q")
    use(box, "edit_file", path="a.py", old_text="y = 1", new_text="y = 2")
    assert (tmp_path / "a.py").read_text() == "x = 1\ny = 2\n"


def test_edit_keeps_windows_line_endings(box, tmp_path):
    (tmp_path / "w.py").write_bytes(b"a = 1\r\nb = 2\r\n")
    use(box, "edit_file", path="w.py", old_text="a = 1\nb = 2", new_text="a = 1\nb = 3")
    assert (tmp_path / "w.py").read_bytes() == b"a = 1\r\nb = 3\r\n"


def test_create_but_never_overwrite(box, tmp_path):
    use(box, "edit_file", path="new/c.py", old_text="", new_text="c = 1\n")
    assert (tmp_path / "new/c.py").read_text() == "c = 1\n"
    with pytest.raises(ToolError, match="exists"):
        use(box, "edit_file", path="a.py", old_text="", new_text="")


def test_command_result_and_no_shell(box):
    assert use(box, "run_command", command="python x.py") == "exit code 3 after 0.1s\nboom"
    for command in ("ls | wc", "ls && ls", "ls > out", "ls ; ls"):
        with pytest.raises(ToolError, match="no shell"):
            use(box, "run_command", command=command)


def test_schemas_are_plain_json_schema():
    for tool in TOOLS:
        schema = tool.json_schema()
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is False
        assert "$ref" not in str(schema)
