#!/usr/bin/env python3
"""Offline, non-invasive inspector for an owner-supplied Ethereum wallet backup.

The script only reads JSON structure and reports format/KDF metadata.
It never prints encrypted payloads, passwords, seeds, or private keys.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def describe(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("Wallet backup must be a JSON object")

    result: dict[str, Any] = {
        "json_object": True,
        "top_level_fields": sorted(str(k) for k in data.keys()),
    }

    # Standard Web3 Secret Storage / geth keystore
    crypto = data.get("crypto") or data.get("Crypto")
    if isinstance(crypto, dict):
        kdf = crypto.get("kdf")
        params = crypto.get("kdfparams")
        cipher = crypto.get("cipher")
        result.update({
            "format": "web3_secret_storage_v3_or_compatible",
            "address_present": isinstance(data.get("address"), str),
            "version": data.get("version"),
            "kdf": kdf if isinstance(kdf, str) else None,
            "cipher": cipher if isinstance(cipher, str) else None,
            "kdf_parameters": {},
        })
        if isinstance(params, dict):
            # Report only computational parameters; never salts or ciphertext.
            for key in ("dklen", "n", "r", "p", "c", "prf"):
                if key in params and isinstance(params[key], (str, int)):
                    result["kdf_parameters"][key] = params[key]
        return result

    # Legacy Ethereum presale backup files used a different schema.
    legacy_fields = {"encseed", "ethaddr", "salt"}
    if legacy_fields.issubset(data.keys()):
        result.update({
            "format": "legacy_ethereum_presale_wallet_candidate",
            "eth_address_present": isinstance(data.get("ethaddr"), str),
            "encrypted_seed_present": isinstance(data.get("encseed"), str),
            "salt_present": isinstance(data.get("salt"), str),
        })
        return result

    result["format"] = "unrecognized_or_incomplete"
    result["recognized_keystore_fields"] = [
        key for key in ("address", "crypto", "Crypto", "encseed", "ethaddr", "salt")
        if key in data
    ]
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inspect an owner-provided Ethereum wallet JSON backup offline"
    )
    parser.add_argument("wallet_json", type=Path)
    args = parser.parse_args()

    if not args.wallet_json.is_file():
        parser.error("input file does not exist or is not a regular file")

    raw = args.wallet_json.read_bytes()
    try:
        data = json.loads(raw.decode("utf-8-sig"))
        report = describe(data)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"status": "invalid_input", "error": str(exc)}, indent=2))
        return 2

    report["file_size_bytes"] = len(raw)
    report["sha256"] = hashlib.sha256(raw).hexdigest()
    report["sensitive_values_printed"] = False
    report["next_step"] = (
        "Preserve the original and work only on a verified forensic copy. "
        "Do not upload this file or disclose its password/contents."
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
