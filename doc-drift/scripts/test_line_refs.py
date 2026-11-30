"""Tests for line_refs.py — synthetic files, known answers."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from line_refs import check_text  # noqa: E402


def _mk(tmp_path):
    src = tmp_path / "pkg" / "scanner.py"
    src.parent.mkdir()
    body = ["x = 1"] * 20
    body[14] = "for _alias, _mod, _fn in ["
    src.write_text("\n".join(body) + "\n", encoding="utf-8")
    return tmp_path


def _st(text, root):
    return [r["status"] for r in check_text(text, [root])]


def test_count_drift(tmp_path):
    root = _mk(tmp_path)
    assert _st("scanner.py L1-3 — 파일 25줄", root).count("COUNT_DRIFT") == 1


def test_count_ok_paren_form(tmp_path):
    root = _mk(tmp_path)
    assert "COUNT_DRIFT" not in _st("pkg/scanner.py (20L, render)", root)


def test_count_english_form(tmp_path):
    root = _mk(tmp_path)
    assert "COUNT_DRIFT" in _st("scanner.py L1-3 (25 lines)", root)
    assert "COUNT_DRIFT" not in _st("scanner.py L1-3 (20 lines)", root)


def test_beyond_eof(tmp_path):
    root = _mk(tmp_path)
    assert _st("scanner.py L30-40", root) == ["BEYOND_EOF"]


def test_anchor_moved_and_ok(tmp_path):
    root = _mk(tmp_path)
    assert _st("scanner.py L2-4(`for _alias, _mod, _fn in [`)", root) == ["ANCHOR_MOVED"]
    assert _st("scanner.py L14-16(`for _alias, _mod, _fn in [`)", root) == ["OK"]


def test_unanchored_is_not_ok(tmp_path):
    root = _mk(tmp_path)
    assert _st("scanner.py L5-6", root) == ["UNANCHORED"]


def test_time_not_a_line_and_anchor_binds_nearest(tmp_path):
    root = _mk(tmp_path)
    assert _st("scanner.py (20:13) runs nightly", root) == []
    st = _st("scanner.py L1-3(tabs)·loop L14-16(`for _alias, _mod, _fn in [`)", root)
    assert st == ["UNANCHORED"]  # first range has no anchor; second range's anchor is in place


def test_missing_and_no_ref(tmp_path):
    root = _mk(tmp_path)
    assert _st("ghost.py L3", root) == ["MISSING"]
    assert _st("scanner.py is a file", root) == []  # negative control: no line ref, no report
