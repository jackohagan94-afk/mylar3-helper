import json
import os
import shutil
from datetime import datetime, timezone

MAPPINGS_FILE = "mappings.json"


def _path():
    return os.environ.get("MYLAR3_MAPPINGS", MAPPINGS_FILE)


def load() -> dict:
    fp = _path()
    if not os.path.exists(fp):
        return {"version": 1, "imports": {}}
    with open(fp) as f:
        return json.load(f)


def _save(data: dict) -> None:
    fp = _path()
    tmp = fp + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    shutil.move(tmp, fp)


def record_import(filename: str, publisher: str, file_path: str) -> None:
    data = load()
    data["imports"][filename] = {
        "publisher": publisher,
        "file_path": file_path,
        "imported_at": datetime.now(timezone.utc).isoformat(),
    }
    _save(data)


def has_imported(filename: str) -> bool:
    data = load()
    return filename in data.get("imports", {})
