import json
import os
import shutil
import hashlib
from datetime import datetime, timezone

MAPPINGS_FILE = "mappings.json"


def _path():
    return os.environ.get("MYLAR3_MAPPINGS", MAPPINGS_FILE)


def load() -> dict:
    fp = _path()
    if not os.path.exists(fp):
        return {"version": 2, "imports": {}, "content_hashes": {}}
    with open(fp) as f:
        return json.load(f)


def _save(data: dict) -> None:
    fp = _path()
    tmp = fp + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    shutil.move(tmp, fp)


def _file_hash(file_path: str) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def record_import(filename: str, publisher: str, file_path: str) -> None:
    data = load()
    content_hash = _file_hash(file_path)
    data["imports"][filename] = {
        "publisher": publisher,
        "file_path": file_path,
        "content_hash": content_hash,
        "imported_at": datetime.now(timezone.utc).isoformat(),
    }
    data["content_hashes"][content_hash] = filename
    _save(data)


def has_imported(filename: str) -> bool:
    data = load()
    return filename in data.get("imports", {})


def is_content_duplicate(file_path: str) -> tuple[bool, str | None]:
    """Check if a file's content was already imported (handles renames)."""
    if not os.path.exists(file_path):
        return False, None
    content_hash = _file_hash(file_path)
    data = load()
    existing = data.get("content_hashes", {}).get(content_hash)
    if existing:
        return True, existing
    return False, None


def get_imported_count() -> int:
    data = load()
    return len(data.get("imports", {}))
