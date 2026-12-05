#!/usr/bin/env python3
"""Offline, owner-authorized Ethereum 2014 presale wallet recovery.

Tests only password candidates explicitly supplied in a local text file.
Supports the legacy encseed format: PBKDF2-HMAC-SHA256 (2000 rounds),
AES-128-CBC, then Keccak(seed) -> secp256k1 private key.
No network access. Never prints or uploads recovered secrets.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import sys
import unicodedata
from pathlib import Path

try:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import unpad
    from eth_hash.auto import keccak
    from eth_keys import keys
except ImportError:
    print("Missing dependencies. Install: pip install pycryptodome eth-hash[pycryptodome] eth-keys", file=sys.stderr)
    raise SystemExit(2)


def password_variants(candidate: str):
    seen = set()
    forms = [
        candidate,
        unicodedata.normalize("NFC", candidate),
        unicodedata.normalize("NFD", candidate),
        unicodedata.normalize("NFKC", candidate),
        unicodedata.normalize("NFKD", candidate),
    ]
    for form in forms:
        for encoding in ("utf-8", "latin-1"):
            try:
                raw = form.encode(encoding)
            except UnicodeEncodeError:
                continue
            if raw not in seen:
                seen.add(raw)
                yield raw


def load_wallet(path: Path):
    raw = path.read_bytes()
    obj = json.loads(raw.decode("utf-8-sig"))
    encseed_hex = obj.get("encseed")
    expected = obj.get("ethaddr")
    if not isinstance(encseed_hex, str) or not isinstance(expected, str):
        raise ValueError("Not a legacy Ethereum presale wallet: encseed/ethaddr missing")
    blob = bytes.fromhex(encseed_hex.removeprefix("0x"))
    if len(blob) < 32 or (len(blob) - 16) % AES.block_size:
        raise ValueError("Invalid encseed length")
    expected = expected.lower().removeprefix("0x")
    if len(expected) != 40:
        raise ValueError("Invalid ethaddr field")
    return blob[:16], blob[16:], expected


def derive_address(seed: bytes) -> tuple[bytes, str]:
    # The original presale derivation hashes the decrypted seed bytes with Keccak-256.
    private_key = keccak(seed)
    if int.from_bytes(private_key, "big") == 0:
        raise ValueError("Invalid derived private key")
    public_key = keys.PrivateKey(private_key).public_key
    address = public_key.to_canonical_address().hex()
    return private_key, address


def try_candidate(password_bytes: bytes, iv: bytes, ciphertext: bytes, expected: str):
    derived = hashlib.pbkdf2_hmac("sha256", password_bytes, password_bytes, 2000, dklen=16)
    try:
        padded = AES.new(derived, AES.MODE_CBC, iv).decrypt(ciphertext)
        seed = unpad(padded, AES.block_size)
        private_key, address = derive_address(seed)
    except (ValueError, OverflowError):
        return None
    if address == expected:
        return private_key
    return None


def main():
    parser = argparse.ArgumentParser(description="Offline Ethereum presale wallet password recovery")
    parser.add_argument("wallet", type=Path, help="Local copy of ethereum_wallet_backup.json")
    parser.add_argument("candidates", type=Path, help="One remembered password candidate per line")
    parser.add_argument("--out", type=Path, default=Path("recovered-key.txt"),
                        help="Local output file (created exclusively, permissions 0600)")
    args = parser.parse_args()

    if not args.wallet.is_file() or not args.candidates.is_file():
        parser.error("wallet and candidate files must exist locally")
    if args.out.exists():
        parser.error("output file already exists; refusing to overwrite")

    iv, ciphertext, expected = load_wallet(args.wallet)
    count = 0
    with args.candidates.open("r", encoding="utf-8-sig", errors="strict") as source:
        for line in source:
            candidate = line.rstrip("\r\n")
            if not candidate:
                continue
            for variant in password_variants(candidate):
                count += 1
                private_key = try_candidate(variant, iv, ciphertext, expected)
                if private_key is not None:
                    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
                    fd = os.open(args.out, flags, 0o600)
                    with os.fdopen(fd, "w", encoding="ascii") as output:
                        output.write("0x" + private_key.hex() + "\n")
                    print("RECOVERY_SUCCESS")
                    print("Verified address:", "0x" + expected)
                    print("Secret saved locally with owner-only permissions:", args.out)
                    return 0
    print("NO_MATCH")
    print("Candidates tested:", count)
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR:", str(exc), file=sys.stderr)
        raise SystemExit(2)
