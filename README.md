# Mylar3 CBL Import

Import CBL reading lists from [CBL-ReadingLists](https://github.com/DieselTech/CBL-ReadingLists) into [Mylar3](https://github.com/MylarComics/mylar3).

```
CBL-ReadingLists ──► Scan .cbl files ──► Upload to Mylar3 ──► Track progress
```

## Quick Start

```bash
git clone <repo-url> mylar3-helper
cd mylar3-helper
cp lists.example.json lists.json    # edit with your Mylar3 URL
python3 cbl_import.py
```

## CLI Options

| Option | Default | Description |
|---|---|---|
| `--config FILE` | `lists.json` | Config file |
| `--cbl-dir DIR` | from config | Local CBL repo directory |
| `--delay SECS` | `2.0` | Min delay between uploads |
| `--dry-run` | off | Preview only |
| `--log-file FILE` | `cbl_import.log` | Log output path |

## Configuration

Copy `lists.example.json` to `lists.json`:

```json
{
  "mylar3": {
    "url": "http://localhost:8090",
    "username": "",
    "password": ""
  },
  "cbl_repo": {
    "url": "https://github.com/DieselTech/CBL-ReadingLists.git",
    "branch": "main",
    "local_dir": "CBL-ReadingLists"
  }
}
```

## How It Works

1. **Clone/Update** the CBL-ReadingLists repo
2. **Scan** all `.cbl` files in the repo (organized by publisher)
3. **Validate** each file via `POST /checkCBLFile`
4. **Import** each file via `POST /processCBLFile`
5. **Track** progress in `mappings.json` for resume support

## Data Files

| File | Purpose |
|---|---|
| `mappings.json` | Cross-run dedup store — auto-created |
| `cbl_import.log` | Append-only log |

## License

MIT
