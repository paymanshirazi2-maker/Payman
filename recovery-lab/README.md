# Payman Wallet Recovery Lab — Phase 1

A read-only Ethereum Mainnet address audit utility for a documented, owner-authorized recovery engagement.

## What it does
- Queries chain ID, latest block, ETH balance, account nonce, and contract-code presence through public Ethereum JSON-RPC.
- Prints a JSON report and an Etherscan link.
- Makes no transaction and never requests or handles private keys, seed phrases, passwords, or wallet files.

## Run
Requires Python 3.10+ and network access to an Ethereum Mainnet JSON-RPC endpoint.

```bash
python address_audit.py
```

Use a different address or RPC endpoint:

```bash
python address_audit.py --address 0x... --rpc https://your-mainnet-rpc.example
```

Or set `ETH_RPC_URL` in the environment.

## Scope and limits
This tool only reads public chain state. It cannot determine the wallet's original software, password, seed phrase, or private key. An address alone does not provide enough information to recover a key. Transaction history should be reviewed separately in a reputable block explorer.

Any subsequent file-based recovery work must be performed only on copies of materials supplied by the wallet owner under written authorization. Never upload wallet files, seed phrases, private keys, or passwords to GitHub or third-party websites.
