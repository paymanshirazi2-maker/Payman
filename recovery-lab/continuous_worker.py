#!/usr/bin/env python3
"""24/7 local recovery supervisor. All wallet data and secrets stay on this device."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import sys
import time
from pathlib import Path

from presale_wallet_recover import load_wallet as load_presale, password_variants, try_candidate
from keystore_v3_recover import load_keystore, decrypt_candidate


STOP = False


def stop_handler(_signum, _frame):
    global STOP
    STOP = True


def fingerprint(paths):
    digest = hashlib.sha256()
    for path in paths:
        digest.update(str(path.resolve()).encode())
        digest.update(str(path.stat().st_size).encode())
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def write_secret(path: Path, private_key: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as output:
        output.write("0x" + private_key.hex() + "\n")


def read_state(path: Path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_state(path: Path, state: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    os.chmod(temp, 0o600)
    temp.replace(path)


def try_wallet(wallet: Path, candidates: Path, out_dir: Path):
    obj = json.loads(wallet.read_text(encoding="utf-8-sig"))
    secret_path = out_dir / (wallet.stem + ".recovered-key.txt")
    if secret_path.exists():
        return "OUTPUT_EXISTS", None

    if isinstance(obj, dict) and isinstance(obj.get("encseed"), str):
        iv, ciphertext, expected = load_presale(wallet)
        with candidates.open("r", encoding="utf-8-sig") as source:
            for line in source:
                candidate = line.rstrip("\r\n")
                if not candidate:
                    continue
                for variant in password_variants(candidate):
                    key = try_candidate(variant, iv, ciphertext, expected)
                    if key is not None:
                        write_secret(secret_path, key)
                        return "RECOVERY_SUCCESS", "0x" + expected
        return "NO_MATCH", None

    crypto, params, iv, salt, ciphertext, expected = load_keystore(wallet)
    with candidates.open("r", encoding="utf-8-sig") as source:
        for line in source:
            candidate = line.rstrip("\r\n")
            if not candidate:
                continue
            for variant in password_variants(candidate):
                result = decrypt_candidate(variant, crypto, params, iv, salt, ciphertext, expected)
                if result:
                    key, address = result
                    write_secret(secret_path, key)
                    return "RECOVERY_SUCCESS", "0x" + address
    return "NO_MATCH", None


def scan_once(wallet_dir: Path, candidates: Path, out_dir: Path, state_path: Path):
    if not wallet_dir.is_dir() or not candidates.is_file():
        print("WAITING_FOR_INPUT")
        return
    wallets = sorted(p for p in wallet_dir.rglob("*")
                     if p.is_file() and not p.is_symlink()
                     and (p.suffix.lower() == ".json" or p.name.startswith("UTC--")))
    if not wallets:
        print("NO_WALLET_BACKUPS_FOUND")
        return
    state = read_state(state_path)
    for wallet in wallets:
        try:
            stamp = fingerprint([wallet, candidates])
            old = state.get(str(wallet.resolve()), {})
            if old.get("fingerprint") == stamp and old.get("status") in {
                "NO_MATCH", "RECOVERY_SUCCESS", "OUTPUT_EXISTS", "UNSUPPORTED"
            }:
                continue
            print("CHECKING:", wallet.name, flush=True)
            try:
                status, address = try_wallet(wallet, candidates, out_dir)
            except (ValueError, OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
                status, address = "UNSUPPORTED", None
                print("FILE_ERROR:", wallet.name, str(exc), flush=True)
            state[str(wallet.resolve())] = {
                "fingerprint": stamp, "status": status, "verified_address": address,
                "checked_at_unix": int(time.time())
            }
            save_state(state_path, state)
            print(status, wallet.name, address or "", flush=True)
        except OSError as exc:
            print("SCAN_ERROR:", wallet.name, str(exc), flush=True)


def main():
    parser = argparse.ArgumentParser(description="24/7 local Ethereum wallet recovery supervisor")
    parser.add_argument("--wallet-dir", type=Path, default=Path("wallet-backups"))
    parser.add_argument("--candidates", type=Path, default=Path("password-candidates.txt"))
    parser.add_argument("--out-dir", type=Path, default=Path("recovered"))
    parser.add_argument("--state", type=Path, default=Path("recovery-state.json"))
    parser.add_argument("--interval", type=int, default=60, help="Polling interval in seconds")
    parser.add_argument("--once", action="store_true", help="Run one scan and exit")
    args = parser.parse_args()
    if args.interval < 10:
        parser.error("--interval must be at least 10 seconds")
    signal.signal(signal.SIGINT, stop_handler)
    signal.signal(signal.SIGTERM, stop_handler)
    print("LOCAL_RECOVERY_SUPERVISOR_STARTED", flush=True)
    while not STOP:
        scan_once(args.wallet_dir, args.candidates, args.out_dir, args.state)
        if args.once or STOP:
            break
        for _ in range(args.interval):
            if STOP:
                break
            time.sleep(1)
    print("SUPERVISOR_STOPPED", flush=True)


if __name__ == "__main__":
    main()
