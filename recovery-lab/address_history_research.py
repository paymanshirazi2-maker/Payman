#!/usr/bin/env python3
"""Evidence-led, read-only Ethereum history research for an authorized case.

Uses the documented Etherscan API V2. It never requests, derives, guesses,
stores, or transmits private keys, seed phrases, wallet files, or passwords.
Counterparties are addresses only; no ownership attribution is attempted.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TARGET_DEFAULT = "0x2B6eD29A95753C3Ad948348e3e7b1A251080Ffb9"
API_DEFAULT = "https://api.etherscan.io/v2/api"
KINDS = ("txlist", "txlistinternal", "tokentx", "tokennfttx")
FIELDS = {
    "txlist": ("hash", "timeStamp", "blockNumber", "from", "to", "value", "gasUsed", "isError", "functionName", "input", "contractAddress"),
    "txlistinternal": ("hash", "timeStamp", "blockNumber", "from", "to", "value", "type", "isError", "contractAddress"),
    "tokentx": ("hash", "timeStamp", "blockNumber", "from", "to", "value", "tokenName", "tokenSymbol", "tokenDecimal", "contractAddress"),
    "tokennfttx": ("hash", "timeStamp", "blockNumber", "from", "to", "tokenName", "tokenSymbol", "tokenID", "contractAddress"),
}


class ExplorerError(RuntimeError):
    pass


def valid_address(value: str) -> str:
    value = value.strip()
    if len(value) != 42 or not value.startswith("0x"):
        raise ValueError("address must be a 42-character 0x-prefixed address")
    try:
        int(value[2:], 16)
    except ValueError as exc:
        raise ValueError("address contains non-hexadecimal characters") from exc
    return value


def request_page(endpoint: str, api_key: str, action: str, address: str,
                 page: int, offset: int, timeout: int = 30) -> list[dict[str, Any]]:
    params = {
        "chainid": "1", "module": "account", "action": action,
        "address": address, "startblock": "0", "endblock": "999999999",
        "page": str(page), "offset": str(offset), "sort": "asc",
        "apikey": api_key,
    }
    url = endpoint + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "Payman-Public-Chain-Research/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ExplorerError(f"{action} request failed: {exc}") from exc
    status = str(payload.get("status", ""))
    result = payload.get("result")
    if status == "0":
        message = str(payload.get("message", ""))
        if isinstance(result, str) and ("no transactions" in result.lower() or "no records" in result.lower()):
            return []
        if "no transactions" in message.lower() or "no records" in message.lower():
            return []
        raise ExplorerError(f"{action}: {message}: {result}")
    if not isinstance(result, list):
        raise ExplorerError(f"{action}: explorer returned an unexpected response")
    return result


def fetch_all(endpoint: str, api_key: str, action: str, address: str,
              offset: int = 10000, max_pages: int = 100, delay: float = 0.25) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for page in range(1, max_pages + 1):
        batch = request_page(endpoint, api_key, action, address, page, offset)
        rows.extend(batch)
        if len(batch) < offset:
            return rows
        if delay:
            time.sleep(delay)
    raise ExplorerError(f"{action}: reached --max-pages={max_pages}; increase the limit to complete the history")


def _int(value: Any) -> int:
    try:
        return int(str(value or "0"), 10)
    except (TypeError, ValueError):
        return 0


def normalize(kind: str, row: dict[str, Any]) -> dict[str, Any]:
    tx = {field: row.get(field) for field in FIELDS[kind]}
    tx["kind"] = kind
    tx["timestamp"] = _int(row.get("timeStamp"))
    tx["block"] = _int(row.get("blockNumber"))
    tx["from"] = str(row.get("from") or "").lower()
    tx["to"] = str(row.get("to") or "").lower()
    tx["hash"] = str(row.get("hash") or "")
    tx["contract"] = str(row.get("contractAddress") or "").lower()
    tx["value_raw"] = str(row.get("value") or "0")
    tx["utc"] = datetime.fromtimestamp(tx["timestamp"], timezone.utc).isoformat() if tx["timestamp"] else None
    return tx


def build_report(address: str, collections: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    all_rows = [normalize(kind, row) for kind, rows in collections.items() for row in rows]
    all_rows.sort(key=lambda x: (x["block"], x["timestamp"], x["hash"], x["kind"]))
    unique_hashes = sorted({row["hash"] for row in all_rows if row["hash"]})
    counterparties: Counter[str] = Counter()
    contract_counts: Counter[str] = Counter()
    for row in all_rows:
        for field in ("from", "to"):
            party = row[field]
            if party and party != address.lower():
                counterparties[party] += 1
        if row["contract"]:
            contract_counts[row["contract"]] += 1
    timestamps = [r["timestamp"] for r in all_rows if r["timestamp"]]
    blocks = [r["block"] for r in all_rows if r["block"]]
    kind_counts = {kind: len(rows) for kind, rows in collections.items()}
    return {
        "schema": "payman.ethereum-address-history.v1",
        "network": "Ethereum Mainnet",
        "chain_id": 1,
        "address": address,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "coverage": {
            "sources": ["Etherscan API V2 account.txlist", "account.txlistinternal",
                        "account.tokentx", "account.tokennfttx"],
            "record_counts_by_type": kind_counts,
            "records_total": len(all_rows),
            "unique_transaction_hashes": len(unique_hashes),
            "first_activity_utc": datetime.fromtimestamp(min(timestamps), timezone.utc).isoformat() if timestamps else None,
            "last_activity_utc": datetime.fromtimestamp(max(timestamps), timezone.utc).isoformat() if timestamps else None,
            "first_block": min(blocks) if blocks else None,
            "last_block": max(blocks) if blocks else None,
            "complete_within_configured_page_limit": True,
        },
        "observations": {
            "transaction_types": dict(kind_counts),
            "most_frequent_counterparty_addresses": [
                {"address": a, "observed_record_references": n}
                for a, n in counterparties.most_common(100)
            ],
            "contract_addresses_seen": [
                {"address": a, "records": n} for a, n in contract_counts.most_common(100)
            ],
        },
        "transactions": all_rows,
        "transaction_hashes": unique_hashes,
        "limitations": [
            "Explorer indexing and API coverage may be incomplete or change over time.",
            "The four account endpoints do not prove that every possible event or protocol interaction is represented.",
            "An address appearing as a counterparty or contract does not establish who controls it or why it interacted.",
            "Public transaction history cannot reveal a private key, seed phrase, password, or encrypted wallet backup.",
            "This report is research evidence, not proof of identity, ownership, contract validity, or recoverability."
        ],
    }


def write_outputs(report: dict[str, Any], out_json: Path, out_csv: Path | None,
                  out_md: Path | None) -> None:
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if out_csv:
        rows = report["transactions"]
        columns = ["kind", "hash", "utc", "block", "from", "to", "value_raw", "contract",
                   "tokenName", "tokenSymbol", "tokenID", "functionName", "isError"]
        with out_csv.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
    if out_md:
        c = report["coverage"]
        lines = [
            "# Ethereum address history report", "",
            f"- Address: `{report['address']}`",
            f"- Network: {report['network']}",
            f"- Generated: {report['generated_at']}",
            f"- Records: {c['records_total']} ({c['unique_transaction_hashes']} unique transaction hashes)",
            f"- First activity: {c['first_activity_utc'] or 'not found'}",
            f"- Last activity: {c['last_activity_utc'] or 'not found'}",
            f"- Block range: {c['first_block']} – {c['last_block']}", "",
            "## Record counts", "",
        ]
        lines.extend(f"- {k}: {v}" for k, v in c["record_counts_by_type"].items())
        lines += ["", "## Most frequent observed counterparties", "",
                  "| Address | Record references |", "|---|---:|"]
        lines.extend(f"| `{x['address']}` | {x['observed_record_references']} |"
                     for x in report["observations"]["most_frequent_counterparty_addresses"][:25])
        lines += ["", "## Limitations", ""]
        lines.extend(f"- {item}" for item in report["limitations"])
        lines += ["", "## Explorer reference", "",
                  f"https://etherscan.io/address/{report['address']}", ""]
        out_md.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only Ethereum address transaction-history research")
    parser.add_argument("--address", default=TARGET_DEFAULT)
    parser.add_argument("--api-url", default=os.environ.get("ETHERSCAN_API_URL", API_DEFAULT))
    parser.add_argument("--api-key", default=os.environ.get("ETHERSCAN_API_KEY"))
    parser.add_argument("--out", default="address-history.json")
    parser.add_argument("--csv", default="address-history.csv")
    parser.add_argument("--markdown", default="address-history.md")
    parser.add_argument("--offset", type=int, default=10000)
    parser.add_argument("--max-pages", type=int, default=100)
    parser.add_argument("--delay", type=float, default=0.25)
    args = parser.parse_args(argv)
    try:
        address = valid_address(args.address)
        if not args.api_key:
            raise ValueError("set ETHERSCAN_API_KEY; never commit the key to Git")
        if not (1 <= args.offset <= 10000) or args.max_pages < 1 or args.delay < 0:
            raise ValueError("invalid pagination or delay setting")
        data = {}
        for kind in KINDS:
            data[kind] = fetch_all(args.api_url, args.api_key, kind, address,
                                   args.offset, args.max_pages, args.delay)
        report = build_report(address, data)
        write_outputs(report, Path(args.out), Path(args.csv) if args.csv else None,
                      Path(args.markdown) if args.markdown else None)
    except (ValueError, ExplorerError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({
        "status": "complete",
        "address": address,
        "record_counts": report["coverage"]["record_counts_by_type"],
        "records_total": report["coverage"]["records_total"],
        "outputs": [p for p in (args.out, args.csv, args.markdown) if p],
        "note": "Public-chain research only; this does not recover or expose a private key."
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
