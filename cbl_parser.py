"""
CBL file parser and directory scanner.
"""

from __future__ import annotations
import os
import re
from typing import List


def find_cbl_files(root_dir: str) -> list[dict]:
    """Walk directory tree and find all .cbl files."""
    cbl_files = []
    for dirpath, dirnames, filenames in os.walk(root_dir):
        for filename in filenames:
            if filename.lower().endswith(".cbl"):
                full_path = os.path.join(dirpath, filename)
                # Extract publisher from path relative to root
                rel_path = os.path.relpath(dirpath, root_dir)
                parts = rel_path.split(os.sep)
                publisher = parts[0] if parts and parts[0] else "Unknown"
                cbl_files.append({
                    "path": full_path,
                    "name": filename,
                    "publisher": publisher,
                    "rel_dir": rel_path,
                })
    return sorted(cbl_files, key=lambda f: (f["publisher"], f["name"]))


def parse_cbl_preview(file_path: str) -> dict:
    """Parse a CBL XML file to extract basic info (name, issue count)."""
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()

        name_match = re.search(r"<Name>(.*?)</Name>", content)
        issues_match = re.search(r"<NumIssues>(\d+)</NumIssues>", content)
        books = re.findall(r"<Book\s", content)

        return {
            "name": name_match.group(1) if name_match else os.path.basename(file_path),
            "num_issues": int(issues_match.group(1)) if issues_match else len(books),
            "book_count": len(books),
        }
    except Exception:
        return {
            "name": os.path.basename(file_path),
            "num_issues": 0,
            "book_count": 0,
        }
