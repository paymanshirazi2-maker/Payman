# Ethereum Address Monitor

Read-only starter for the public Ethereum address:

`0x3144ab6a14cae3f7be60951f39fdf0d5fe9d0868`

## Run

```bash
python ethereum-monitor/monitor.py
```

Poll every 60 seconds:

```bash
python ethereum-monitor/monitor.py --watch
```

Optional: set another JSON-RPC endpoint with `--rpc https://...`.

## Safety and scope

- Queries Ethereum Mainnet (chain ID 1) using public JSON-RPC methods only.
- Reads ETH balance, transaction count (nonce), and whether the address has contract code.
- Does not connect a wallet, request a seed phrase/private key, sign transactions, or move funds.
- This is **not** an ETH mining-pool connection. Ethereum Mainnet mining ended with The Merge in September 2022; current consensus is proof-of-stake. Staking requires an explicit user-controlled deposit/validator or pool workflow.
- Public address monitoring does not establish who owns the address.
