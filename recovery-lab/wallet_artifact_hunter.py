#!/usr/bin/env python3
"""Find legacy Ethereum wallet artifacts locally without exposing secrets.

Scans user-selected folders and ZIP/TAR archives. It never decrypts wallets,
tries passwords, uploads data, or prints JSON contents/private material.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tarfile
import zipfile
from pathlib import Path
from typing import Iterator

MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_ARCHIVE_MEMBER_BYTES = 8 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 5000
ARCHIVE_SUFFIXES = {".zip", ".tar", ".tgz", ".gz", ".bz2", ".xz"}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def classify_json(data: bytes) -> tuple[str | None, str | None]:
    try:
        obj = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, None
    if not isinstance(obj, dict):
        return None, None

    # Ethereum presale wallet JSON: ethaddr + encseed.
    if isinstance(obj.get("ethaddr"), str) and isinstance(obj.get("encseed"), str):
        return "ethereum-presale", obj["ethaddr"]

    # Web3 Secret Storage v3 / geth keystore.
    crypto = obj.get("crypto") or obj.get("Crypto")
    if isinstance(crypto, dict):
        if all(k in crypto for k in ("cipher", "ciphertext", "kdf", "cipherparams")):
            address = obj.get("address")
            return "ethereum-keystore-v3", address if isinstance(address, str) else None

    return None, None


def inspect_bytes(data: bytes, label: str) -> dict | None:
    if len(data) > MAX_FILE_BYTES:
        return None
    kind, address = classify_json(data)
    if not kind:
        return None
    return {
        "location": label,
        "type": kind,
        "public_address": address,
        "size_bytes": len(data),
        "sha256": sha256(data),
    }


def archive_members(path: Path) -> Iterator[tuple[str, bytes]]:
    """Yield bounded regular-file members; never extract to disk."""
    count = 0
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as zf:
            for info in zf.infolist():
                count += 1
                if count > MAX_ARCHIVE_MEMBERS:
                    break
                if info.is_dir() or info.file_size > MAX_ARCHIVE_MEMBER_BYTES:
                    continue
                try:
                    with zf.open(info) as stream:
                        data = stream.read(MAX_ARCHIVE_MEMBER_BYTES + 1)
                    if len(data) <= MAX_ARCHIVE_MEMBER_BYTES:
                        yield info.filename, data
                except (OSError, RuntimeError, zipfile.BadZipFile):
                    continue
        return

    try:
        if tarfile.is_tarfile(path):
            with tarfile.open(path, "r:*") as tf:
                for member in tf:
                    count += 1
                    if count > MAX_ARCHIVE_MEMBERS:
                        break
                    if not member.isfile() or member.size > MAX_ARCHIVE_MEMBER_BYTES:
                        continue
                    stream = tf.extractfile(member)
                    if stream is None:
                        continue
                    data = stream.read(MAX_ARCHIVE_MEMBER_BYTES + 1)
                    if len(data) <= MAX_ARCHIVE_MEMBER_BYTES:
                        yield member.name, data
    except (OSError, tarfile.TarError):
        return


def scan(roots: list[Path]) -> list[dict]:
    found: list[dict] = []
    seen: set[str] = set()
    for root in roots:
        if not root.exists():
            continue
        paths = [root] if root.is_file() else root.rglob("*")
        for path in paths:
            try:
                if path.is_symlink() or not path.is_file():
                    continue
                resolved = str(path.resolve())
                if resolved in seen:
                    continue
                seen.add(resolved)
                if path.stat().st_size <= MAX_FILE_BYTES:
                    try:
                        data = path.read_bytes()
                        hit = inspect_bytes(data, str(path))
                        if hit:
                            found.append(hit)
                    except OSError:
                        pass
                if path.suffix.lower() in ARCHIVE_SUFFIXES:
                    for member_name, data in archive_members(path):
                        hit = inspect_bytes(data, f"{path}!/{member_name}")
                        if hit:
                            found.append(hit)
            except OSError:
                continue
    return found


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Local-only discovery of Ethereum presale and v3 keystore files."
    )
    parser.add_argument("paths", nargs="+", help="Folders or files to inspect")
    parser.add_argument("--out", default="wallet-artifact-report.json",
                        help="Report path (default: wallet-artifact-report.json)")
    args = parser.parse_args()
    results = scan([Path(p).expanduser() for p in args.paths])
    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "scanner": "wallet-artifact-hunter",
        "matches": len(results),
        "artifacts": results,
        "notice": "Metadata only. No secrets, passwords, or wallet contents are exported."
    }, indent=2), encoding="utf-8")
    print(f"بررسی تمام شد؛ فایل‌های کیف پول شناسایی‌شده: {len(results)}")
    print(f"گزارش محلی: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
