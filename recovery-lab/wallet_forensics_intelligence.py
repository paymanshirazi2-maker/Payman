#!/usr/bin/env python3
"""Wallet Forensics Intelligence: bounded, local-only evidence correlation.

Finds and correlates owner-supplied Ethereum wallet artifacts in folders and
nested ZIP/TAR backups. It exports metadata and a chain-of-custody manifest,
never plaintext secrets, passwords, seeds, or private keys.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import os
import tarfile
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MAX_ARTIFACT = 8 * 1024 * 1024
MAX_MEMBER = 8 * 1024 * 1024
MAX_MEMBERS = 4000
MAX_DEPTH = 3
MAX_TOTAL_BYTES = 256 * 1024 * 1024
ARCHIVE_SUFFIXES = {".zip", ".tar", ".tgz", ".gz", ".bz2", ".xz"}
HEX = set("0123456789abcdefABCDEF")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hex_bytes(value: Any) -> bytes | None:
    if not isinstance(value, str):
        return None
    value = value.removeprefix("0x")
    if len(value) % 2 or any(ch not in HEX for ch in value):
        return None
    try:
        return bytes.fromhex(value)
    except ValueError:
        return None


def inspect_wallet(data: bytes, source: str) -> dict[str, Any] | None:
    if len(data) > MAX_ARTIFACT:
        return None
    try:
        obj = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(obj, dict):
        return None

    common = {
        "source": source,
        "size_bytes": len(data),
        "sha256": digest(data),
        "modified_utc": None,
        "public_address": None,
        "format": None,
        "structural_status": "review",
        "findings": [],
        "recovery_priority": 0,
    }

    # Legacy Ethereum presale wallet.
    if isinstance(obj.get("ethaddr"), str) and isinstance(obj.get("encseed"), str):
        raw = hex_bytes(obj["encseed"])
        address = obj["ethaddr"].removeprefix("0x").lower()
        findings = []
        if len(address) != 40 or any(c not in "0123456789abcdef" for c in address):
            findings.append("invalid_ethaddr_shape")
        if raw is None:
            findings.append("encseed_not_valid_hex")
        elif len(raw) < 32 or (len(raw) - 16) % 16 != 0:
            findings.append("encseed_length_unusual")
        common.update({
            "format": "ethereum-presale",
            "public_address": "0x" + address if len(address) == 40 else None,
            "structural_status": "valid_shape" if not findings else "needs_review",
            "findings": findings,
            "recovery_priority": 90 if not findings else 45,
        })
        return common

    # Web3 Secret Storage v3.
    crypto = obj.get("crypto") or obj.get("Crypto")
    if isinstance(crypto, dict) and all(
        key in crypto for key in ("cipher", "ciphertext", "kdf", "cipherparams", "kdfparams", "mac")
    ):
        findings = []
        cipher = crypto.get("cipher")
        ciphertext = hex_bytes(crypto.get("ciphertext"))
        mac = hex_bytes(crypto.get("mac"))
        address = obj.get("address")
        if not isinstance(address, str) or len(address.removeprefix("0x")) != 40:
            findings.append("address_missing_or_malformed")
        else:
            address = "0x" + address.removeprefix("0x").lower()
        if cipher != "aes-128-ctr":
            findings.append("unsupported_or_unusual_cipher")
        if ciphertext is None or len(ciphertext) == 0:
            findings.append("ciphertext_missing_or_invalid")
        if mac is None or len(mac) != 32:
            findings.append("mac_missing_or_wrong_length")
        kdf = crypto.get("kdf")
        params = crypto.get("kdfparams")
        if kdf not in ("scrypt", "pbkdf2"):
            findings.append("unknown_kdf")
        elif not isinstance(params, dict):
            findings.append("kdf_parameters_malformed")
        elif kdf == "scrypt":
            n, r, p = params.get("n"), params.get("r"), params.get("p")
            if not all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in (n, r, p)):
                findings.append("scrypt_parameters_invalid")
            elif n > 2**20 or r > 32 or p > 32:
                findings.append("scrypt_parameters_excessive")
        elif kdf == "pbkdf2":
            c = params.get("c")
            if not isinstance(c, int) or isinstance(c, bool) or not 1 <= c <= 10_000_000:
                findings.append("pbkdf2_iterations_invalid")
            if params.get("prf") not in ("hmac-sha256", "hmac-sha512"):
                findings.append("pbkdf2_prf_unusual")
        common.update({
            "format": "ethereum-keystore-v3",
            "public_address": address,
            "structural_status": "valid_shape" if not findings else "needs_review",
            "findings": findings,
            "recovery_priority": 85 if not findings else 40,
        })
        return common
    return None


def iter_archive(data: bytes, name: str):
    """Yield (member name, bytes); never extracts archive members to disk."""
    bio = io.BytesIO(data)
    try:
        with zipfile.ZipFile(bio) as zf:
            for index, info in enumerate(zf.infolist()):
                if index >= MAX_MEMBERS:
                    break
                if info.is_dir() or info.file_size > MAX_MEMBER:
                    continue
                try:
                    with zf.open(info) as stream:
                        payload = stream.read(MAX_MEMBER + 1)
                    if len(payload) <= MAX_MEMBER:
                        yield info.filename, payload
                except (OSError, RuntimeError, zipfile.BadZipFile):
                    continue
            return
    except (zipfile.BadZipFile, OSError, ValueError):
        pass
    bio = io.BytesIO(data)
    try:
        with tarfile.open(fileobj=bio, mode="r:*") as tf:
            for index, member in enumerate(tf):
                if index >= MAX_MEMBERS:
                    break
                if not member.isfile() or member.size > MAX_MEMBER:
                    continue
                stream = tf.extractfile(member)
                if stream is None:
                    continue
                payload = stream.read(MAX_MEMBER + 1)
                if len(payload) <= MAX_MEMBER:
                    yield member.name, payload
    except (tarfile.TarError, OSError, ValueError):
        return


class ForensicScan:
    def __init__(self):
        self.artifacts: list[dict[str, Any]] = []
        self.visited_files = 0
        self.skipped_large = 0
        self.skipped_links = 0
        self.total_bytes = 0
        self.archive_members = 0
        self.errors: list[str] = []
        self.seen_hashes: set[str] = set()

    def add_payload(self, data: bytes, source: str, depth: int, modified: str | None):
        self.total_bytes += len(data)
        if self.total_bytes > MAX_TOTAL_BYTES:
            return
        hit = inspect_wallet(data, source)
        if hit:
            hit["modified_utc"] = modified
            self.artifacts.append(hit)
        if depth >= MAX_DEPTH or len(data) > MAX_TOTAL_BYTES:
            return
        # Nested archives are identified by their signatures, not filename alone.
        for member_name, payload in iter_archive(data, source):
            self.archive_members += 1
            if self.archive_members > MAX_MEMBERS:
                return
            self.add_payload(payload, source + "!/" + member_name, depth + 1, modified)

    def scan(self, roots: list[Path]):
        for root in roots:
            if not root.exists():
                self.errors.append("missing_root:" + str(root))
                continue
            paths = [root] if root.is_file() else root.rglob("*")
            for path in paths:
                try:
                    if path.is_symlink():
                        self.skipped_links += 1
                        continue
                    if not path.is_file():
                        continue
                    stat = path.stat()
                    if stat.st_size > MAX_ARTIFACT and path.suffix.lower() not in ARCHIVE_SUFFIXES:
                        self.skipped_large += 1
                        continue
                    if self.total_bytes >= MAX_TOTAL_BYTES:
                        self.errors.append("total_scan_byte_limit_reached")
                        return
                    if path.stat().st_size > MAX_TOTAL_BYTES:
                        self.skipped_large += 1
                        continue
                    raw = path.read_bytes()
                    self.visited_files += 1
                    modified = datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat()
                    self.add_payload(raw, str(path), 0, modified)
                except (OSError, PermissionError) as exc:
                    self.errors.append("unreadable:" + str(path) + ":" + type(exc).__name__)

    def build_report(self, roots: list[Path]) -> dict[str, Any]:
        by_hash: dict[str, list[dict]] = defaultdict(list)
        by_address: dict[str, list[dict]] = defaultdict(list)
        for item in self.artifacts:
            by_hash[item["sha256"]].append(item)
            if item.get("public_address"):
                by_address[item["public_address"]].append(item)
        duplicates = [
            {"sha256": key, "copies": len(items), "locations": [x["source"] for x in items]}
            for key, items in by_hash.items() if len(items) > 1
        ]
        clusters = [
            {
                "public_address": address,
                "artifact_count": len(items),
                "formats": sorted({x["format"] for x in items}),
                "distinct_hashes": len({x["sha256"] for x in items}),
                "locations": [x["source"] for x in items],
            }
            for address, items in by_address.items()
        ]
        ranked = sorted(self.artifacts, key=lambda x: (x["recovery_priority"], x["modified_utc"] or ""), reverse=True)
        return {
            "schema": "wallet-forensics-intelligence/v1",
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "scope": [str(p) for p in roots],
            "privacy": "local metadata only; no secrets, passwords, seeds or private keys are collected",
            "limits": {"max_artifact_bytes": MAX_ARTIFACT, "max_total_bytes": MAX_TOTAL_BYTES,
                       "max_archive_depth": MAX_DEPTH, "max_archive_members": MAX_MEMBERS},
            "statistics": {
                "files_visited": self.visited_files,
                "wallet_artifacts": len(self.artifacts),
                "duplicate_groups": len(duplicates),
                "address_clusters": len(clusters),
                "archive_members_examined": self.archive_members,
                "skipped_large": self.skipped_large,
                "skipped_symlinks": self.skipped_links,
                "bytes_examined": self.total_bytes,
            },
            "artifacts": ranked,
            "duplicate_groups": duplicates,
            "address_clusters": clusters,
            "warnings": self.errors,
            "interpretation": [
                "Priority is a structural triage score, not a probability of recovering a key.",
                "A structurally valid encrypted wallet still requires its owner's password or other legitimate recovery material.",
                "Matching public addresses group likely wallet versions; matching SHA-256 hashes identify byte-identical copies.",
                "The report does not prove ownership, authenticity, or that a password is known."
            ],
        }


def write_html(report: dict[str, Any], target: Path):
    # JSON is escaped before embedding; report contains metadata only.
    payload = json.dumps(report, ensure_ascii=False).replace("</", "<\\/")
    title = "Wallet Forensics Intelligence"
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>
body{{font:15px system-ui;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#172033;background:#f5f7fb}}
h1{{font-size:1.7rem}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}}
.card,section{{background:white;border:1px solid #dce2ed;border-radius:12px;padding:14px;margin:12px 0}}
.metric{{font-size:1.6rem;font-weight:700}}small,.muted{{color:#5d687b}}table{{width:100%;border-collapse:collapse;display:block;overflow:auto}}
td,th{{text-align:left;padding:9px;border-bottom:1px solid #e6eaf0;vertical-align:top}}
code{{overflow-wrap:anywhere}}.tag{{padding:3px 7px;border-radius:7px;background:#edf1f8}}
</style><h1>{title}</h1><p class="muted">Local-only metadata report · {html.escape(report["created_utc"])}</p>
<div class="grid">{''.join(f'<div class="card"><small>{html.escape(k.replace("_"," ").title())}</small><div class="metric">{v}</div></div>' for k,v in report["statistics"].items())}</div>
<section><h2>Wallet artifacts</h2><table><tr><th>Priority</th><th>Format</th><th>Address</th><th>Status</th><th>Location</th><th>SHA-256</th></tr>
{''.join('<tr><td>'+str(a["recovery_priority"])+'</td><td>'+html.escape(str(a["format"]))+'</td><td><code>'+html.escape(str(a["public_address"]))+'</code></td><td>'+html.escape(a["structural_status"])+'<br><small>'+html.escape(', '.join(a["findings"]))+'</small></td><td>'+html.escape(a["source"])+'</td><td><code>'+a["sha256"][:16]+'…</code></td></tr>' for a in report["artifacts"])}
</table></section>
<section><h2>Address clusters</h2><pre>{html.escape(json.dumps(report["address_clusters"],ensure_ascii=False,indent=2))}</pre></section>
<section><h2>Duplicate copies</h2><pre>{html.escape(json.dumps(report["duplicate_groups"],ensure_ascii=False,indent=2))}</pre></section>
<section><h2>Interpretation and limits</h2><ul>{''.join('<li>'+html.escape(x)+'</li>' for x in report["interpretation"])}</ul></section>
<script type="application/json" id="report">{payload}</script></html>"""
    target.write_text(page, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Correlate owner-supplied Ethereum wallet backups locally.")
    parser.add_argument("paths", nargs="+", help="Explicit folders or backup files to scan")
    parser.add_argument("--out", default="forensic-report.json")
    parser.add_argument("--html", default="forensic-report.html")
    args = parser.parse_args()
    roots = [Path(p).expanduser() for p in args.paths]
    scanner = ForensicScan()
    scanner.scan(roots)
    report = scanner.build_report(roots)
    out = Path(args.out).expanduser()
    html_out = Path(args.html).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    html_out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_html(report, html_out)
    stats = report["statistics"]
    print("گزارش تحلیل ساخته شد.")
    print("فایل‌های بررسی‌شده:", stats["files_visited"])
    print("کیف پول‌های شناسایی‌شده:", stats["wallet_artifacts"])
    print("گروه نسخه‌های تکراری:", stats["duplicate_groups"])
    print("گروه آدرس‌ها:", stats["address_clusters"])
    print("گزارش JSON:", out)
    print("گزارش HTML:", html_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
