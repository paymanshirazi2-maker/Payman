#!/usr/bin/env python3
"""Offline, owner-authorized Web3 Secret Storage v3 recovery.

Tests only explicit password candidates from a local file. Supports scrypt/PBKDF2
and AES-128-CTR. No network access; never prints or uploads secret material.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import hmac
import json
import os
import sys
import unicodedata
from pathlib import Path

try:
    from Crypto.Cipher import AES
    from eth_hash.auto import keccak
    from eth_keys import keys
from eth_keys.constants import SECPK1_N
except ImportError:
    print("Install: pip install pycryptodome eth-hash[pycryptodome] eth-keys", file=sys.stderr)
    raise SystemExit(2)


def password_variants(candidate: str):
    seen = set()
    for form in (candidate, *(unicodedata.normalize(n, candidate)
                              for n in ("NFC", "NFD", "NFKC", "NFKD"))):
        for encoding in ("utf-8", "latin-1"):
            try:
                raw = form.encode(encoding)
            except UnicodeEncodeError:
                continue
            if raw not in seen:
                seen.add(raw)
                yield raw


def _hex(value, field, length=None):
    if not isinstance(value, str):
        raise ValueError(f"Invalid {field}")
    try:
        raw = bytes.fromhex(value.removeprefix("0x"))
    except ValueError as exc:
        raise ValueError(f"Invalid hex in {field}") from exc
    if length is not None and len(raw) != length:
        raise ValueError(f"Invalid {field} length")
    return raw


def load_keystore(path: Path):
    obj = json.loads(path.read_text(encoding="utf-8-sig"))
    return load_keystore_from_object(obj)


def load_keystore_from_object(obj):
    if not isinstance(obj, dict) or obj.get("version") != 3:
        raise ValueError("Expected Web3 Secret Storage version 3 JSON")
    crypto = obj.get("crypto") or obj.get("Crypto")
    if not isinstance(crypto, dict) or crypto.get("cipher") != "aes-128-ctr":
        raise ValueError("Only Web3 v3 AES-128-CTR keystores are supported")
    params = crypto.get("kdfparams")
    cipherparams = crypto.get("cipherparams")
    if not isinstance(params, dict) or not isinstance(cipherparams, dict):
        raise ValueError("Missing KDF or cipher parameters")
    ciphertext = _hex(crypto.get("ciphertext"), "ciphertext")
    if not ciphertext or len(ciphertext) > 128:
        raise ValueError("Unexpected encrypted key length")
    iv = _hex(cipherparams.get("iv"), "iv", 16)
    salt = _hex(params.get("salt"), "salt")
    if not 8 <= len(salt) <= 64 or params.get("dklen") != 32:
        raise ValueError("Unsupported salt or derived-key length")
    kdf = crypto.get("kdf")
    if kdf == "pbkdf2":
        if params.get("prf") != "hmac-sha256":
            raise ValueError("Unsupported PBKDF2 PRF")
        c = params.get("c")
        if not isinstance(c, int) or not 1 <= c <= 10_000_000:
            raise ValueError("Unsafe/invalid PBKDF2 iteration count")
    elif kdf == "scrypt":
        n, r, p = (params.get(k) for k in ("n", "r", "p"))
        if (not all(isinstance(x, int) for x in (n, r, p))
                or n < 2 or n > 2**20 or n & (n - 1)
                or not 1 <= r <= 32 or not 1 <= p <= 16):
            raise ValueError("Unsafe/invalid scrypt parameters")
    else:
        raise ValueError("Unsupported KDF; expected scrypt or pbkdf2")
    expected = obj.get("address")
    if expected is not None:
        if not isinstance(expected, str) or len(expected.removeprefix("0x")) != 40:
            raise ValueError("Invalid keystore address")
        expected = expected.lower().removeprefix("0x")
    return crypto, params, iv, salt, ciphertext, expected


def derive_key(password: bytes, kdf: str, params: dict, salt: bytes) -> bytes:
    if kdf == "pbkdf2":
        return hashlib.pbkdf2_hmac("sha256", password, salt, params["c"], dklen=32)
    n, r, p = params["n"], params["r"], params["p"]
    maxmem = max(64 * 1024 * 1024, 256 * n * r + 2 * 1024 * 1024)
    return hashlib.scrypt(password, salt=salt, n=n, r=r, p=p, dklen=32, maxmem=maxmem)


def decrypt_candidate(password: bytes, crypto: dict, params: dict,
                      iv: bytes, salt: bytes, ciphertext: bytes, expected: str | None):
    derived = derive_key(password, crypto["kdf"], params, salt)
    actual_mac = keccak(derived[16:32] + ciphertext)
    claimed_mac = _hex(crypto.get("mac"), "mac", 32)
    if not hmac.compare_digest(actual_mac, claimed_mac):
        return None
    private_key = AES.new(derived[:16], AES.MODE_CTR, nonce=b"", initial_value=int.from_bytes(iv, "big")).decrypt(ciphertext)
    if len(private_key) != 32 or not 0 < int.from_bytes(private_key, "big") < SECPK1_N:
        return None
    address = keys.PrivateKey(private_key).public_key.to_canonical_address().hex()
    if expected is not None and address != expected:
        return None
    return private_key, address


def main():
    parser = argparse.ArgumentParser(description="Offline Web3 v3 keystore recovery")
    parser.add_argument("keystore", type=Path)
    parser.add_argument("candidates", type=Path, help="Local text file: one remembered password per line")
    parser.add_argument("--out", type=Path, default=Path("recovered-key.txt"))
    args = parser.parse_args()
    if not args.keystore.is_file() or not args.candidates.is_file():
        parser.error("Both input files must exist locally")
    if args.out.exists():
        parser.error("Output exists; refusing to overwrite")
    crypto, params, iv, salt, ciphertext, expected = load_keystore(args.keystore)
    tested = 0
    with args.candidates.open("r", encoding="utf-8-sig") as source:
        for line in source:
            candidate = line.rstrip("\r\n")
            if not candidate:
                continue
            for variant in password_variants(candidate):
                tested += 1
                result = decrypt_candidate(variant, crypto, params, iv, salt, ciphertext, expected)
                if result:
                    private_key, address = result
                    fd = os.open(args.out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                    with os.fdopen(fd, "w", encoding="ascii") as output:
                        output.write("0x" + private_key.hex() + "\n")
                    print("RECOVERY_SUCCESS")
                    print("Verified address:", "0x" + address)
                    print("Secret saved locally with owner-only permissions:", args.out)
                    return 0
    print("NO_MATCH")
    print("Candidates tested:", tested)
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError, MemoryError) as exc:
        print("ERROR:", str(exc), file=sys.stderr)
        raise SystemExit(2)
