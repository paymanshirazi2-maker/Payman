#!/usr/bin/env python3
"""Inventory likely Ethereum wallet backup files in a user-selected local folder.

Read-only: reports paths, formats, sizes and SHA-256 fingerprints only.
Never prints JSON contents, encrypted payloads, passwords or key material.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from presale_wallet_inspect import describe


MAX_FILE_SIZE = 20 * 1024 * 1024


def inspect_file(path: Path) -> dict:
    stat = path.stat(follow_symlinks=False)
    if stat.st_size > MAX_FILE_SIZE:
        return {"path": str(path), "format": "skipped_file_too_large",
                "file_size_bytes": stat.st_size}
    try:
        raw = path.read_bytes()
        obj = json.loads(raw.decode("utf-8-sig"))
        report = describe(obj)
        return {
            "path": str(path),
            "format": report.get("format", "unknown"),
            "file_size_bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "address_field_present": bool(
                isinstance(obj, dict) and any(k in obj for k in ("address", "ethaddr"))
            ),
            "sensitive_values_printed": False,
        }
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return {"path": str(path), "format": "not_recognized_json",
                "file_size_bytes": stat.st_size}


def inventory(root: Path) -> list[dict]:
    if not root.is_dir():
        raise ValueError("The selected path must be a directory")
    found = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        if path.suffix.lower() == ".json" or path.name.startswith("UTC--"):
            found.append(inspect_file(path))
    return found


def main():
    parser = argparse.ArgumentParser(description="Inventory local Ethereum wallet backup files")
    parser.add_argument("folder", type=Path, help="Local folder to scan")
    parser.add_argument("--out", type=Path, help="Optional JSON report path")
    args = parser.parse_args()
    report = {"scanned_folder": str(args.folder), "files": inventory(args.folder)}
    rendered = json.dumps(report, indent=2)
    if args.out:
        args.out.write_text(rendered + "\n", encoding="utf-8")
        print("REPORT_SAVED:", args.out)
    else:
        print(rendered)


if __name__ == "__main__":
    main()
