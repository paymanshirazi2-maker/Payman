#!/usr/bin/env python3
"""Read-only Ethereum address audit for an explicitly authorized recovery case.

This tool queries public Ethereum JSON-RPC data only. It does not derive,
guess, brute-force, request, store, or transmit private keys or seed phrases.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from decimal import Decimal
from typing import Any

TARGET_DEFAULT = "0x2B6eD29A95753C3Ad948348e3e7b1A251080Ffb9"
RPC_DEFAULT = "https://ethereum-rpc.publicnode.com"


class RpcError(RuntimeError):
    pass


def rpc_call(url: str, method: str, params: list[Any]) -> Any:
    payload = json.dumps({
        "jsonrpc": "2.0",
        "id": 1,
        "method": method,
        "params": params,
    }).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "Payman-Recovery-Audit/1.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RpcError(f"RPC request failed: {exc}") from exc
    if "error" in result:
        raise RpcError(f"RPC error: {result['error']}")
    return result.get("result")


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only Ethereum address audit")
    parser.add_argument("--address", default=TARGET_DEFAULT, help="Ethereum address to inspect")
    parser.add_argument("--rpc", default=os.environ.get("ETH_RPC_URL", RPC_DEFAULT),
                        help="Ethereum Mainnet JSON-RPC HTTPS endpoint")
    args = parser.parse_args()

    address = args.address.strip()
    if len(address) != 42 or not address.startswith("0x"):
        print("ERROR: address must be a 42-character 0x-prefixed Ethereum address", file=sys.stderr)
        return 2
    try:
        int(address[2:], 16)
    except ValueError:
        print("ERROR: address contains non-hexadecimal characters", file=sys.stderr)
        return 2

    try:
        chain_id = int(rpc_call(args.rpc, "eth_chainId", []), 16)
        if chain_id != 1:
            raise RpcError(f"Wrong network: expected Ethereum Mainnet chainId 1, got {chain_id}")
        latest_block = int(rpc_call(args.rpc, "eth_blockNumber", []), 16)
        balance_wei = int(rpc_call(args.rpc, "eth_getBalance", [address, "latest"]), 16)
        nonce = int(rpc_call(args.rpc, "eth_getTransactionCount", [address, "latest"]), 16)
        code = rpc_call(args.rpc, "eth_getCode", [address, "latest"])
    except (RpcError, TypeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    balance_eth = Decimal(balance_wei) / Decimal(10**18)
    is_contract = bool(code and code != "0x")
    report = {
        "network": "Ethereum Mainnet",
        "chain_id": chain_id,
        "address": address,
        "latest_block": latest_block,
        "balance_wei": str(balance_wei),
        "balance_eth": format(balance_eth, "f"),
        "transaction_count_nonce": nonce,
        "has_contract_code": is_contract,
        "contract_code_bytes": max(0, (len(code) - 2) // 2) if code else 0,
        "explorer": f"https://etherscan.io/address/{address}",
        "limitations": [
            "This is a live read-only RPC snapshot; balances can change.",
            "The nonce is not a complete transaction-history count for all account activity.",
            "An externally owned account normally has no contract code; this does not reveal its private key.",
            "A public address cannot be used to calculate or recover the corresponding private key.",
            "For a real recovery attempt, the owner must supply original wallet files or other recovery material under documented authorization."
        ],
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
