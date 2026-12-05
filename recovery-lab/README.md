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


## Offline 2014 presale recovery utility

`presale_wallet_recover.py` tests only password candidates explicitly supplied in a local text file. It supports the legacy `encseed` format and common Unicode normalization/encoding variants.

Install dependencies locally:

```bash
python -m pip install pycryptodome "eth-hash[pycryptodome]" eth-keys
```

Create a local candidate file (one remembered candidate per line), then run:

```bash
python presale_wallet_recover.py /secure/path/ethereum_wallet_backup.json /secure/path/candidates.txt --out /secure/path/recovered-key.txt
```

The program has no network code. It validates a candidate by deriving the Ethereum address and comparing it with the wallet's embedded address. On success it writes the private key only to a new local file created with owner-only permissions (0600); it never prints the key. Keep the wallet, candidate list, and recovered key off GitHub and all third-party services. Use only a wallet backup and password clues supplied by the wallet owner under written authorization.
