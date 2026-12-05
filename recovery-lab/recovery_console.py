#!/usr/bin/env python3
"""Secure local control plane for owner-authorized Ethereum wallet recovery.

This is an orchestration/diagnostics tool, not a private-key brute forcer.
Wallet files, candidate passwords and recovered keys remain on this device.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_WALLET_DIR = Path("wallet-backups")
DEFAULT_CANDIDATES = Path("password-candidates.txt")
DEFAULT_OUTPUT_DIR = Path("recovered")
DEFAULT_STATE = Path("recovery-state.json")


def private_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f"Unsafe directory path: {path}")
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def setup(args: argparse.Namespace) -> int:
    wallet_dir = args.wallet_dir.expanduser()
    output_dir = args.output_dir.expanduser()
    private_dir(wallet_dir)
    private_dir(output_dir)
    candidate_file = args.candidates.expanduser()
    candidate_file.parent.mkdir(parents=True, exist_ok=True)
    if candidate_file.is_symlink():
        raise ValueError("Candidate file must not be a symbolic link")
    if not candidate_file.exists():
        fd = os.open(candidate_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)
    elif not candidate_file.is_file():
        raise ValueError("Candidate path is not a regular file")
    else:
        os.chmod(candidate_file, 0o600)
    print("WORKSPACE_READY")
    print("Wallet folder:", wallet_dir)
    print("Candidate file:", candidate_file)
    print("Private output folder:", output_dir)
    print("Add only remembered password candidates locally; never upload these files.")
    return 0


def doctor() -> int:
    print("PYTHON:", sys.version.split()[0])
    missing = []
    for module in ("Crypto", "eth_hash", "eth_keys"):
        try:
            __import__(module)
            print("DEPENDENCY_OK:", module)
        except Exception:
            missing.append(module)
            print("DEPENDENCY_MISSING:", module)
    py_files = sorted(HERE.glob("*.py"))
    syntax_errors = []
    for path in py_files:
        try:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        except (OSError, SyntaxError) as exc:
            syntax_errors.append((path.name, str(exc)))
    print("PYTHON_FILES_CHECKED:", len(py_files))
    if syntax_errors:
        for name, error in syntax_errors:
            print("SYNTAX_ERROR:", name, error)
    else:
        print("SYNTAX_CHECK: PASS")
    if missing:
        print("Install: python -m pip install pycryptodome \"eth-hash[pycryptodome]\" eth-keys")
        return 2
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    tests = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", str(HERE),
         "-p", "test_*.py", "-v"],
        cwd=str(HERE), env=env, check=False,
    )
    print("UNIT_TEST_EXIT_CODE:", tests.returncode)
    return 1 if syntax_errors or tests.returncode else 0


def run_tool(script: str, arguments: list[str]) -> int:
    target = HERE / script
    if not target.is_file():
        raise FileNotFoundError(f"Required tool missing: {script}")
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run([sys.executable, str(target), *arguments],
                            cwd=str(HERE), env=env, check=False)
    return result.returncode


def hunt(args: argparse.Namespace) -> int:
    output_dir = args.output_dir.expanduser()
    private_dir(output_dir)
    report = output_dir / "wallet-artifact-report.json"
    return run_tool("wallet_artifact_hunter.py",
                    [*(str(p.expanduser()) for p in args.paths), "--out", str(report)])


def evidence(args: argparse.Namespace) -> int:
    return run_tool("evidence_ledger.py", ["scan", *(str(p.expanduser()) for p in args.paths), "--out-dir", str(args.out_dir.expanduser())])


def verify_evidence(args: argparse.Namespace) -> int:
    return run_tool("evidence_ledger.py", ["verify", str(args.ledger.expanduser())])


def history(args: argparse.Namespace) -> int:
    argv = ["--address", args.address, "--out", str(args.json_out),
            "--csv", str(args.csv_out), "--markdown", str(args.markdown_out),
            "--offset", str(args.offset), "--max-pages", str(args.max_pages)]
    if args.api_url:
        argv.extend(["--api-url", args.api_url])
    return run_tool("address_history_research.py", argv)


def worker(args: argparse.Namespace, once: bool) -> int:
    wallet_dir = args.wallet_dir.expanduser()
    candidates = args.candidates.expanduser()
    output_dir = args.output_dir.expanduser()
    state = args.state.expanduser()
    if wallet_dir.is_symlink() or not wallet_dir.is_dir():
        raise ValueError("Wallet folder does not exist or is unsafe; run setup first")
    if candidates.is_symlink() or not candidates.is_file():
        raise ValueError("Local candidate file does not exist or is unsafe; run setup first")
    private_dir(output_dir)
    os.chmod(candidates, 0o600)
    argv = [
        "--wallet-dir", str(wallet_dir),
        "--candidates", str(candidates),
        "--out-dir", str(output_dir),
        "--state", str(state),
        "--interval", str(args.interval),
    ]
    if once:
        argv.append("--once")
    return run_tool("continuous_worker.py", argv)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Secure local control panel for Ethereum wallet backup recovery"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("setup", help="Create private local folders and an empty candidate file")
    p.add_argument("--wallet-dir", type=Path, default=DEFAULT_WALLET_DIR)
    p.add_argument("--candidates", type=Path, default=DEFAULT_CANDIDATES)
    p.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    p.set_defaults(func=setup)

    p = sub.add_parser("doctor", help="Check dependencies, syntax and offline unit tests")
    p.set_defaults(func=lambda _args: doctor())

    p = sub.add_parser("hunt", help="Find wallet files in selected folders and archives")
    p.add_argument("paths", nargs="+", type=Path)
    p.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    p.set_defaults(func=hunt)

    p = sub.add_parser("evidence", help="Create a local tamper-evident evidence inventory")
    p.add_argument("paths", nargs="+", type=Path)
    p.add_argument("--out-dir", type=Path, default=Path("evidence-output"))
    p.set_defaults(func=evidence)

    p = sub.add_parser("verify-evidence", help="Verify the evidence hash chain")
    p.add_argument("ledger", type=Path)
    p.set_defaults(func=verify_evidence)

    p = sub.add_parser("history", help="Fetch public address history into JSON, CSV and Markdown")
    p.add_argument("--address", default="0x2B6eD29A95753C3Ad948348e3e7b1A251080Ffb9")
    p.add_argument("--api-url", default=None)
    p.add_argument("--json-out", type=Path, default=Path("address-history.json"))
    p.add_argument("--csv-out", type=Path, default=Path("address-history.csv"))
    p.add_argument("--markdown-out", type=Path, default=Path("address-history.md"))
    p.add_argument("--offset", type=int, default=10000)
    p.add_argument("--max-pages", type=int, default=100)
    p.set_defaults(func=history)

    for name, is_once in (("once", True), ("watch", False)):
        p = sub.add_parser(name, help="Run one recovery pass" if is_once else "Run the local supervisor continuously")
        p.add_argument("--wallet-dir", type=Path, default=DEFAULT_WALLET_DIR)
        p.add_argument("--candidates", type=Path, default=DEFAULT_CANDIDATES)
        p.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
        p.add_argument("--state", type=Path, default=DEFAULT_STATE)
        p.add_argument("--interval", type=int, default=60)
        p.set_defaults(func=lambda args, once=is_once: worker(args, once))
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if getattr(args, "interval", 10) < 10:
        parser.error("--interval must be at least 10 seconds")
    try:
        return args.func(args)
    except (OSError, ValueError, RuntimeError) as exc:
        print("ERROR:", str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
