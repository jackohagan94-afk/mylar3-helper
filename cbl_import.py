"""
cbl-import  v1.0.0
CBL reading list import pipeline for Mylar3.

Clones/updates the CBL-ReadingLists repo, finds all .cbl files,
and uploads them to Mylar3 via session-authenticated multipart form.

Usage:
    python3 cbl_import.py [options]

Options:
    --config FILE           lists.json path (default: lists.json)
    --cbl-dir DIR           Local CBL repo directory (cloned if missing)
    --dry-run               preview only, no uploads
    --log-file FILE         write logs to file (default: cbl_import.log)
    --no-log-file           disable file logging
    --delay SECONDS         pause between uploads (default: 2.0)
    --workers N             parallel uploads (default: 1)
"""

from __future__ import annotations
import json
import sys
import os
import signal
import argparse
import time
from log import log, summary, init_log_file, close_log
from mylar3 import Mylar3Client
from cbl_parser import find_cbl_files, parse_cbl_preview, clean_cbl_file
from persist import has_imported, record_import, is_content_duplicate, load as load_persist
from ratelimit import TokenBucket

VERSION = "1.0.0"

# ── Graceful shutdown ────────────────────────────────────────
_shutdown = False


def _handle_sigint(sig, frame):
    global _shutdown
    if _shutdown:
        sys.exit(1)
    _shutdown = True
    log("SYS", 0, 0, "Pipeline", "signal", "Ctrl+C received, finishing current file...")


signal.signal(signal.SIGINT, _handle_sigint)


def _cleanup_temp(clean_path, original_path):
    if clean_path != original_path and os.path.exists(clean_path):
        os.unlink(clean_path)


def _check_shutdown():
    if _shutdown:
        log("SYS", 0, 0, "Pipeline", "abort", "shutting down gracefully")
        close_log()
        sys.exit(0)


# ── Config ───────────────────────────────────────────────────
def load_config(path: str) -> dict:
    with open(path) as f:
        return json.load(f)


def _validate_config(config: dict) -> list[str]:
    errors = []
    if "mylar3" not in config:
        errors.append("missing 'mylar3' section in config")
    else:
        if "url" not in config["mylar3"]:
            errors.append("mylar3.url is required")
    if "cbl_repo" not in config:
        errors.append("missing 'cbl_repo' section in config")
    else:
        if "url" not in config["cbl_repo"]:
            errors.append("cbl_repo.url is required")
    return errors


# ── Git ──────────────────────────────────────────────────────
def _ensure_cbl_repo(config: dict, cbl_dir: str | None) -> str:
    repo_url = config["cbl_repo"]["url"]
    branch = config["cbl_repo"].get("branch", "main")
    target = cbl_dir or config["cbl_repo"].get("local_dir", "CBL-ReadingLists")

    if os.path.exists(os.path.join(target, ".git")):
        log("GIT", 0, 0, "CBL Repo", "update", f"pulling existing repo at {target}")
        os.system(f'git -C "{target}" pull origin {branch}')
    else:
        log("GIT", 0, 0, "CBL Repo", "clone", f"cloning {repo_url} to {target}")
        os.system(f'git clone --branch {branch} --depth 1 "{repo_url}" "{target}"')

    return target


# ── Main ─────────────────────────────────────────────────────
def main():
    global _shutdown

    parser = argparse.ArgumentParser(description="Mylar3 CBL reading list import pipeline")
    parser.add_argument("--config", default="lists.json")
    parser.add_argument("--cbl-dir", default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--log-file", default="cbl_import.log")
    parser.add_argument("--no-log-file", action="store_true")
    parser.add_argument("--delay", type=float, default=2.0)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--version", action="version", version=f"cbl-import v{VERSION}")
    args = parser.parse_args()

    if not args.no_log_file:
        init_log_file(args.log_file)

    # Load config
    try:
        config = load_config(args.config)
    except FileNotFoundError:
        print(f"ERROR: config not found: {args.config}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"ERROR: invalid JSON: {e}")
        sys.exit(1)

    config_errors = _validate_config(config)
    if config_errors:
        for e in config_errors:
            log("CFG", 0, 0, "Config", "error", e)
        sys.exit(1)
    log("CFG", 0, 0, "Config", "ok", f"loaded {args.config}")

    # Ensure CBL repo
    cbl_dir = _ensure_cbl_repo(config, args.cbl_dir)
    _check_shutdown()

    # Find all .cbl files
    cbl_files = find_cbl_files(cbl_dir)
    log("SCAN", 0, 0, "CBL Files", "found", f"{len(cbl_files)} .cbl files in {cbl_dir}")

    # Filter out already-imported (by name and content hash)
    before = len(cbl_files)
    filtered = []
    content_skipped = 0
    for f in cbl_files:
        if has_imported(f["name"]):
            continue
        is_dup, orig_name = is_content_duplicate(f["path"])
        if is_dup:
            content_skipped += 1
            log("DEDUP", 0, 0, f["name"], f["publisher"],
                f"content matches already-imported '{orig_name}', skipping")
            continue
        filtered.append(f)
    cbl_files = filtered
    skipped = before - len(cbl_files)
    if skipped:
        log("RESUME", 0, 0, "Resume", "skip", f"{skipped} already imported ({content_skipped} by content hash)")

    if not cbl_files:
        log("SYS", 0, 0, "Pipeline", "done", "nothing to import")
        close_log()
        return

    # Connect to Mylar3
    mylar_cfg = config["mylar3"]
    mylar = Mylar3Client(
        url=mylar_cfg["url"],
        username=mylar_cfg.get("username"),
        password=mylar_cfg.get("password"),
        api_key=mylar_cfg.get("api_key"),
    )

    if not args.dry_run:
        if not mylar.login():
            log("AUTH", 0, 0, "Mylar3", "error", "login failed")
            sys.exit(1)
        log("AUTH", 0, 0, "Mylar3", "ok", "authenticated")

    # Connectivity check
    if not args.dry_run:
        try:
            version = mylar.get_version()
            log("SYS", 0, 0, "Mylar3", "connected", f"version={version}")
        except Exception as e:
            log("SYS", 0, 0, "Mylar3", "warn", f"connectivity check failed: {e}")

    _check_shutdown()

    # Process files
    total = len(cbl_files)
    agg = {"imported": 0, "skipped": 0, "errors": 0, "dry_run": 0}
    bucket = TokenBucket(rate=1.0 / args.delay if args.delay > 0 else 10.0, burst=3)

    for i, cbl_file in enumerate(cbl_files, 1):
        path = cbl_file["path"]
        name = cbl_file["name"]
        publisher = cbl_file["publisher"]

        log("IMPORT", i, total, name, publisher, "processing...")

        if args.dry_run:
            log("IMPORT", i, total, name, publisher, "[DRY RUN] would upload")
            agg["dry_run"] += 1
            continue

        bucket.acquire()

        clean_path = clean_cbl_file(path)
        send_path = clean_path

        # Step 1: validate
        try:
            preview = mylar.check_cbl(send_path)
            status = preview.get("status", "unknown")
            missing_volumes = preview.get("missing_volumes", 0)
            missing_issues = preview.get("missing_issues", 0)
            log("IMPORT", i, total, name, publisher,
                f"preview: status={status}  missing_vols={missing_volumes}  missing_issues={missing_issues}")
        except Exception as e:
            log("IMPORT", i, total, name, publisher, f"preview FAILED: {e}")
            agg["errors"] += 1
            _cleanup_temp(clean_path, path)
            continue

        # Step 2: import
        try:
            result = mylar.process_cbl(send_path)
            status = result.get("status", "unknown")
            if status == "success":
                log("IMPORT", i, total, name, publisher, "imported successfully")
                agg["imported"] += 1
                record_import(name, publisher, path)
            else:
                log("IMPORT", i, total, name, publisher, f"import failed: {result.get('message', 'unknown')}")
                agg["errors"] += 1
        except Exception as e:
            log("IMPORT", i, total, name, publisher, f"upload FAILED: {e}")
            agg["errors"] += 1
            _cleanup_temp(clean_path, path)
            continue

        _cleanup_temp(clean_path, path)
        _check_shutdown()

    # ── Final ───────────────────────────────────────────────
    summary("Summary", agg)
    log("SYS", 0, 0, "Pipeline", "done", f"processed {total} files")
    close_log()


if __name__ == "__main__":
    main()
