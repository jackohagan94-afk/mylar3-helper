"""Tests for mylar3-helper CBL import pipeline."""

from __future__ import annotations
import pytest
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cbl_parser import find_cbl_files, parse_cbl_preview
from persist import has_imported, record_import, is_content_duplicate, get_imported_count


# ── CBL Parser ──────────────────────────────────────────────

class TestCBLParser:
    def test_find_cbl_files_no_dir(self):
        files = find_cbl_files(r"C:\does_not_exist")
        assert files == []

    def test_parse_cbl_preview_missing_file(self):
        info = parse_cbl_preview(r"C:\does_not_exist.cbl")
        assert info["num_issues"] == 0

    def test_parse_cbl_preview_valid_file(self, tmp_path):
        cbl = tmp_path / "test.cbl"
        cbl.write_text("""<?xml version="1.0"?>
<ReadingList>
  <Name>Test Reading List</Name>
  <NumIssues>5</NumIssues>
  <Books>
    <Book Series="Test" Number="1" Volume="2020" Year="2020">
      <Database Name="cv" Series="12345" Issue="67890"/>
    </Book>
  </Books>
</ReadingList>""")
        info = parse_cbl_preview(str(cbl))
        assert info["name"] == "Test Reading List"
        assert info["num_issues"] == 5
        assert info["book_count"] == 1


# ── Persist ──────────────────────────────────────────────────

class TestPersist:
    @pytest.fixture(autouse=True)
    def clear_env(self):
        key = "MYLAR3_MAPPINGS"
        old = os.environ.get(key)
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w") as f:
            import json
            json.dump({"version": 2, "imports": {}, "content_hashes": {}}, f)
            fname = f.name
        os.environ[key] = fname
        yield
        os.unlink(fname)
        if old:
            os.environ[key] = old
        else:
            del os.environ[key]

    def test_record_and_has(self):
        record_import("test.cbl", "DC", r"C:\test.cbl")
        assert has_imported("test.cbl") is True
        assert has_imported("other.cbl") is False

    def test_get_imported_count(self):
        assert get_imported_count() == 0
        record_import("a.cbl", "DC", r"C:\a.cbl")
        record_import("b.cbl", "Marvel", r"C:\b.cbl")
        assert get_imported_count() == 2

    def test_content_dedup(self, tmp_path):
        f1 = tmp_path / "list1.cbl"
        f1.write_text("<ReadingList><Name>List 1</Name><Books/></ReadingList>")
        f2 = tmp_path / "list2.cbl"
        f2.write_text("<ReadingList><Name>List 1</Name><Books/></ReadingList>")
        f3 = tmp_path / "list3.cbl"
        f3.write_text("<ReadingList><Name>List 3</Name><Books/></ReadingList>")

        record_import("list1.cbl", "DC", str(f1))

        # Same content as list1 — should be duplicate
        is_dup, orig = is_content_duplicate(str(f2))
        assert is_dup is True
        assert orig == "list1.cbl"

        # Different content — not duplicate
        is_dup, orig = is_content_duplicate(str(f3))
        assert is_dup is False
