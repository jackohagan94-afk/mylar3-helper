"""
CBL file parser and directory scanner.
"""

from __future__ import annotations
import os
import re
import tempfile
import xml.etree.ElementTree as ET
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


def clean_cbl_file(file_path: str) -> str:
    try:
        tree = ET.parse(file_path)
        root = tree.getroot()
    except ET.ParseError:
        return file_path

    ns = {"xsd": "http://www.w3.org/2001/XMLSchema"}
    books = root.findall(".//Book")
    removed = 0
    for book in books:
        cv = book.find(".//Database[@Name='cv']")
        if cv is None:
            parent = root.find(".//Books")
            if parent is not None:
                parent.remove(book)
                removed += 1

    if removed == 0:
        return file_path

    fd, tmp = tempfile.mkstemp(suffix=".cbl", prefix="cbl_clean_")
    try:
        tree.write(tmp, xml_declaration=True, encoding="utf-8")
    except Exception:
        os.close(fd)
        os.unlink(tmp)
        return file_path

    os.close(fd)
    print("     stripped %d entries without ComicVine IDs -> %s" % (removed, tmp))
    return tmp
