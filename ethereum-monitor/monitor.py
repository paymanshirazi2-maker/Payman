#!/usr/bin/env python3
"""Read-only Ethereum address monitor. Never signs or sends transactions."""
import argparse
import json
import time
import urllib.request
from datetime import datetime, timezone

DEFAULT_ADDRESS = "0x3144ab6a14cae3f7be60951f39fdf0d5fe9d0868"
DEFAULT_RPC = "https://ethereum-rpc.publicnode.com"


def rpc(url, method, params):
    payload = json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": method, "params": params
    }).encode()
    request = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        result = json.loads(response.read(1_000_000))
    if "error" in result:
        raise RuntimeError(result["error"].get("message", "RPC error"))
    return result["result"]


def snapshot(url, address):
    chain_id = int(rpc(url, "eth_chainId", []), 16)
    if chain_id != 1:
        raise RuntimeError(f"Wrong network: chain ID {chain_id}; expected Ethereum Mainnet (1)")
    balance_wei = int(rpc(url, "eth_getBalance", [address, "latest"]), 16)
    nonce = int(rpc(url, "eth_getTransactionCount", [address, "latest"]), 16)
    code = rpc(url, "eth_getCode", [address, "latest"])
    return {
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "address": address,
        "network": "Ethereum Mainnet",
        "balance_eth": balance_wei / 10**18,
        "transaction_count": nonce,
        "is_contract": code != "0x",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", default=DEFAULT_ADDRESS)
    parser.add_argument("--rpc", default=DEFAULT_RPC)
    parser.add_argument("--watch", action="store_true", help="poll every 60 seconds")
    args = parser.parse_args()
    if len(args.address) != 42 or not args.address.startswith("0x"):
        parser.error("address must be a 42-character 0x Ethereum address")
    previous = None
    while True:
        try:
            current = snapshot(args.rpc, args.address)
            changed = previous is None or any(
                current[k] != previous[k]
                for k in ("balance_eth", "transaction_count", "is_contract")
            )
            print(json.dumps({**current, "changed": changed}, ensure_ascii=False), flush=True)
            previous = current
        except Exception as exc:
            print(json.dumps({"error": str(exc), "time_utc": datetime.now(timezone.utc).isoformat()}), flush=True)
        if not args.watch:
            break
        time.sleep(60)


if __name__ == "__main__":
    main()
