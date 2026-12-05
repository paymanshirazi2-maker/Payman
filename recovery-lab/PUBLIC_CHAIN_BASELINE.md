# Payman Recovery Lab — Public-chain baseline

**Case target:** `0x2B6eD29A95753C3Ad948348e3e7b1A251080Ffb9`  
**Network:** Ethereum Mainnet  
**Scope:** Public-chain research only. This document does not establish ownership, contract validity, or recoverability.

## Findings from public sources

- Etherscan labels the address as Rain Lõhmus and displays an ETH balance of approximately **250,000.027866855176304921 ETH** in the indexed page snapshot. Balance and fiat value are live/variable and must be rechecked before any report or agreement.
- Etherscan's advanced page reports **182 transactions** and shows no ordinary outgoing transaction entries ("Transactions Sent: Latest: N/A; First: N/A") in the indexed snapshot. This should not be misread as proof that no internal calls, token transfers, or other chain activity exist.
- Decrypt (14 Aug 2025) reported that Lõhmus said he lost access to ETH bought in the 2014 presale and would consider credible recovery help. It reported no outgoing ETH from the labeled wallet at that time, aside from small inbound/dust activity.
- Cointelegraph (7 Nov 2023) reported that the wallet was linked publicly to Lõhmus and that he had said he lost the password/access. The report quoted an offer to consider help, but does not prove any private contract with this team.
- The public address and chain history do **not** reveal the private key, seed phrase, password, wallet file, or original key-generation process.

## Immediate technical conclusion

An address-only attack is not a viable recovery method. Ethereum private keys are generated from a very large cryptographic keyspace; public address derivation is one-way for practical purposes. Do not spend compute budget on random key searching.

The viable research path is evidence-led and owner-authorized:
1. Obtain original wallet software details, device/OS details, backup locations, and any original keystore/encrypted wallet file from the owner.
2. Preserve originals; make forensic copies and record hashes before analysis.
3. Identify the exact wallet format and version before selecting recovery tooling.
4. If an encrypted wallet file is provided, test password candidates derived from owner-provided clues locally, with rate limits and an audit log. Never upload wallet files, seed phrases, private keys, or passwords.
5. Verify the legal authorization and success-fee agreement independently with counsel before handling any recovery material.

## Source links

- Etherscan address: https://etherscan.io/address/0x2b6ed29a95753c3ad948348e3e7b1a251080ffb9
- Etherscan advanced view: https://etherscan.io/address/0x2b6ed29a95753c3ad948348e3e7b1a251080ffb9/advanced
- Decrypt, 14 Aug 2025: https://decrypt.co/335150/qF42LBgAX9i9.php
- Cointelegraph, 7 Nov 2023: https://cointelegraph.com/news/lhv-bank-founder-owner-mystery-stuck-ether

## Status

- Read-only audit script committed: `recovery-lab/address_audit.py`
- This script has not yet been executed against a live RPC endpoint in this repository workflow.
- No wallet file or recovery material has been received.
- No private-key recovery has been performed or claimed.
