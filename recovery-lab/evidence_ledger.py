#!/usr/bin/env python3
"""Payman Evidence Ledger: bounded local evidence acquisition and tamper-evident audit.

The tool records SHA-256 fingerprints and metadata only. It never exports file
contents, passwords, seed phrases, private keys, or encrypted wallet payloads.
Python 3.10+, standard library only.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import stat
import tarfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

SCHEMA = "payman-evidence-ledger/v1"
MAX_FILE = 32 * 1024 * 1024
MAX_TOTAL = 512 * 1024 * 1024
MAX_MEMBERS = 10000
MAX_DEPTH = 4
CHUNK = 1024 * 1024
GENESIS = "0" * 64


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(CHUNK)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_FILE:
                raise ValueError("file_limit_exceeded")
            digest.update(chunk)
    return digest.hexdigest(), size


def classify(data: bytes, name: str) -> dict[str, Any]:
    """Return safe format metadata; never return raw JSON or ciphertext."""
    result: dict[str, Any] = {"kind": "file", "wallet_format": None, "public_address": None}
    lower = name.lower()
    if data.startswith(b"PK\x03\x04"):
        result["kind"] = "zip_archive"
    elif data.startswith((b"\x1f\x8b", b"BZh", b"\xfd7zXZ")):
        result["kind"] = "compressed_archive"
    elif data.startswith(b"ustar"):
        result["kind"] = "tar_archive"
    try:
        obj = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        if lower.endswith((".zip", ".tar", ".tgz", ".gz", ".bz2", ".xz")):
            result["kind"] = "archive_candidate"
        return result
    if not isinstance(obj, dict):
        return result
    if isinstance(obj.get("ethaddr"), str) and isinstance(obj.get("encseed"), str):
        addr = obj["ethaddr"].removeprefix("0x").lower()
        result["kind"] = "wallet_artifact"
        result["wallet_format"] = "ethereum-presale"
        if len(addr) == 40 and all(c in "0123456789abcdef" for c in addr):
            result["public_address"] = "0x" + addr
    else:
        crypto = obj.get("crypto") or obj.get("Crypto")
        if isinstance(crypto, dict) and {"cipher", "ciphertext", "kdf", "cipherparams", "kdfparams", "mac"} <= set(crypto):
            result["kind"] = "wallet_artifact"
            result["wallet_format"] = "ethereum-keystore-v3"
            addr = obj.get("address")
            if isinstance(addr, str):
                addr = addr.removeprefix("0x").lower()
                if len(addr) == 40 and all(c in "0123456789abcdef" for c in addr):
                    result["public_address"] = "0x" + addr
    return result


def archive_members(data: bytes) -> Iterable[tuple[str, bytes]]:
    bio = io.BytesIO(data)
    try:
        with zipfile.ZipFile(bio) as archive:
            for index, info in enumerate(archive.infolist()):
                if index >= MAX_MEMBERS:
                    break
                if info.is_dir() or info.file_size > MAX_FILE:
                    continue
                try:
                    with archive.open(info) as member:
                        payload = member.read(MAX_FILE + 1)
                    if len(payload) <= MAX_FILE:
                        yield info.filename, payload
                except (OSError, RuntimeError, zipfile.BadZipFile):
                    continue
            return
    except (zipfile.BadZipFile, OSError, ValueError):
        pass
    try:
        bio.seek(0)
        with tarfile.open(fileobj=bio, mode="r:*") as archive:
            for index, info in enumerate(archive):
                if index >= MAX_MEMBERS:
                    break
                if not info.isfile() or info.size > MAX_FILE:
                    continue
                member = archive.extractfile(info)
                if member is None:
                    continue
                payload = member.read(MAX_FILE + 1)
                if len(payload) <= MAX_FILE:
                    yield info.name, payload
    except (tarfile.TarError, OSError, ValueError):
        return


class Acquisition:
    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []
        self.errors: list[dict[str, str]] = []
        self.bytes_read = 0
        self.files_seen = 0
        self.members_seen = 0
        self.hash_locations: dict[str, list[str]] = {}

    def add(self, source: str, data: bytes, modified: str | None, depth: int) -> None:
        if len(data) > MAX_FILE or self.bytes_read + len(data) > MAX_TOTAL:
            self.errors.append({"source": source, "error": "acquisition_byte_limit"})
            return
        self.bytes_read += len(data)
        digest = sha256_bytes(data)
        meta = classify(data[:MAX_FILE], source)
        record = {
            "evidence_id": "sha256:" + digest[:20],
            "source": source,
            "sha256": digest,
            "size_bytes": len(data),
            "modified_utc": modified,
            **meta,
        }
        self.records.append(record)
        self.hash_locations.setdefault(digest, []).append(source)
        if depth >= MAX_DEPTH:
            return
        for member_name, payload in archive_members(data):
            self.members_seen += 1
            if self.members_seen > MAX_MEMBERS or self.bytes_read + len(payload) > MAX_TOTAL:
                self.errors.append({"source": source, "error": "archive_limit"})
                break
            self.add(source + "!/" + member_name, payload, modified, depth + 1)

    def scan(self, roots: list[Path]) -> None:
        for root in roots:
            if not root.exists():
                self.errors.append({"source": str(root), "error": "missing_path"})
                continue
            candidates = [root] if root.is_file() else root.rglob("*")
            for path in candidates:
                try:
                    if path.is_symlink():
                        continue
                    if not path.is_file():
                        continue
                    st = path.lstat()
                    if not stat.S_ISREG(st.st_mode):
                        continue
                    if st.st_size > MAX_FILE:
                        self.errors.append({"source": str(path), "error": "file_size_limit"})
                        continue
                    digest, size = hash_file(path)
                    self.files_seen += 1
                    # Re-read only bounded files for format recognition/archive traversal.
                    data = path.read_bytes()
                    if len(data) != size or sha256_bytes(data) != digest:
                        self.errors.append({"source": str(path), "error": "file_changed_during_read"})
                        continue
                    modified = datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat()
                    self.add(str(path), data, modified, 0)
                except (OSError, ValueError) as exc:
                    self.errors.append({"source": str(path), "error": type(exc).__name__})

    def report(self, roots: list[Path]) -> dict[str, Any]:
        duplicates = [
            {"sha256": digest, "copies": len(locations), "locations": locations}
            for digest, locations in sorted(self.hash_locations.items()) if len(locations) > 1
        ]
        clusters: dict[str, list[dict[str, Any]]] = {}
        for record in self.records:
            address = record.get("public_address")
            if address:
                clusters.setdefault(address, []).append(record)
        return {
            "schema": SCHEMA,
            "created_utc": utc_now(),
            "roots": [str(p) for p in roots],
            "privacy": "metadata and SHA-256 only; no file contents or secrets exported",
            "statistics": {
                "filesystem_files_seen": self.files_seen,
                "evidence_records": len(self.records),
                "archive_members_seen": self.members_seen,
                "bytes_read": self.bytes_read,
                "duplicate_groups": len(duplicates),
                "wallet_artifacts": sum(r["kind"] == "wallet_artifact" for r in self.records),
                "address_clusters": len(clusters),
            },
            "evidence": sorted(self.records, key=lambda x: (x["sha256"], x["source"])),
            "duplicates": duplicates,
            "address_clusters": {
                key: [x["evidence_id"] for x in value] for key, value in sorted(clusters.items())
            },
            "errors": self.errors,
        }


def ledger_events(report: dict[str, Any]) -> list[dict[str, Any]]:
    events = []
    previous = GENESIS
    for index, evidence in enumerate(report["evidence"]):
        body = {
            "sequence": index,
            "recorded_utc": report["created_utc"],
            "event": "evidence_acquired",
            "evidence_id": evidence["evidence_id"],
            "source": evidence["source"],
            "sha256": evidence["sha256"],
            "size_bytes": evidence["size_bytes"],
            "previous_event_hash": previous,
        }
        event_hash = sha256_bytes(canonical(body))
        event = {**body, "event_hash": event_hash}
        events.append(event)
        previous = event_hash
    return events


def verify_ledger(events: Any) -> tuple[bool, str]:
    if not isinstance(events, list):
        return False, "ledger_not_a_list"
    previous = GENESIS
    for index, event in enumerate(events):
        if not isinstance(event, dict):
            return False, f"event_{index}_malformed"
        body = {k: v for k, v in event.items() if k != "event_hash"}
        if body.get("sequence") != index:
            return False, f"event_{index}_sequence_mismatch"
        if body.get("previous_event_hash") != previous:
            return False, f"event_{index}_chain_mismatch"
        expected = sha256_bytes(canonical(body))
        if event.get("event_hash") != expected:
            return False, f"event_{index}_hash_mismatch"
        previous = expected
    return True, f"verified_{len(events)}_events"


def write_outputs(report: dict[str, Any], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    events = ledger_events(report)
    (out_dir / "evidence-report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (out_dir / "evidence-ledger.json").write_text(
        json.dumps(events, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    fields = ["evidence_id", "source", "sha256", "size_bytes", "modified_utc",
              "kind", "wallet_format", "public_address"]
    with (out_dir / "evidence.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(report["evidence"])
    rows = []
    for item in report["evidence"]:
        rows.append("<tr>" + "".join(
            "<td>" + html.escape(str(item.get(field) or "")) + "</td>"
            for field in fields
        ) + "</tr>")
    headers = "".join("<th>" + html.escape(x) + "</th>" for x in fields)
    page = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Payman Evidence Ledger</title>
<style>body{font:14px system-ui;margin:2rem;color:#172033}h1{font-size:1.6rem}
.cards{display:flex;flex-wrap:wrap;gap:12px}.card{padding:12px;border:1px solid #ccd4e0;border-radius:10px}
table{border-collapse:collapse;width:100%;margin-top:20px}th,td{padding:8px;border:1px solid #dce2ed;text-align:left;overflow-wrap:anywhere}
th{background:#edf1f7}code{font-size:12px}</style><h1>Payman Evidence Ledger</h1>
<p>Local metadata-only acquisition report. SHA-256 fingerprints; no secrets exported.</p>
<div class="cards">""" + "".join(
        '<div class="card"><b>' + html.escape(str(k)) + '</b><br>' +
        html.escape(str(v)) + '</div>' for k, v in report["statistics"].items()
    ) + "</div><table><thead><tr>" + headers + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></html>"
    (out_dir / "evidence-report.html").write_text(page, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local tamper-evident evidence acquisition")
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="Scan owner-selected local folders")
    scan.add_argument("paths", nargs="+", type=Path)
    scan.add_argument("--out-dir", type=Path, default=Path("evidence-output"))
    verify = sub.add_parser("verify", help="Verify an evidence-ledger JSON file")
    verify.add_argument("ledger", type=Path)
    args = parser.parse_args(argv)
    if args.command == "verify":
        try:
            events = json.loads(args.ledger.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print("VERIFY_FAIL:", type(exc).__name__)
            return 2
        ok, message = verify_ledger(events)
        print(("VERIFY_PASS: " if ok else "VERIFY_FAIL: ") + message)
        return 0 if ok else 1
    acquisition = Acquisition()
    acquisition.scan(args.paths)
    report = acquisition.report(args.paths)
    write_outputs(report, args.out_dir)
    print("ACQUISITION_COMPLETE")
    print("EVIDENCE_RECORDS:", report["statistics"]["evidence_records"])
    print("WALLET_ARTIFACTS:", report["statistics"]["wallet_artifacts"])
    print("DUPLICATE_GROUPS:", report["statistics"]["duplicate_groups"])
    print("OUTPUT_DIR:", args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
