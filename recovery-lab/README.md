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


## Offline Web3 v3 keystore recovery

`keystore_v3_recover.py` supports standard version-3 JSON keystores using scrypt or PBKDF2-HMAC-SHA256 with AES-128-CTR and Keccak MAC verification. It tests only password candidates explicitly provided in a local text file.

Run:

```bash
python keystore_v3_recover.py /secure/path/UTC--wallet.json /secure/path/candidates.txt --out /secure/path/recovered-key.txt
```

The program verifies the keystore MAC and, when present, the embedded address before writing a recovered key to a new local file with mode 0600. It has no network access. Never put wallet backups, candidate passwords, or recovered keys in this repository.

The implementation is covered by the published Web3 Secret Storage v3 PBKDF2 test vector. Install the same dependencies listed above.


Automated syntax checks and offline unit tests run through GitHub Actions on changes to this directory.


## Local wallet-backup inventory

Run `python wallet_inventory.py /path/to/your/local/wallet-backups` to recursively identify JSON wallet backups and report their format, file size and SHA-256 fingerprint. The scanner does not upload files or print wallet contents. It skips symbolic links and files larger than 20 MiB.

## Suggested local workflow

1. Preserve original backups; work from copies.
2. Run `wallet_inventory.py` against the folder containing your own backups.
3. For a legacy presale file, use `presale_wallet_inspect.py`, then `presale_wallet_recover.py`.
4. For a standard UTC/Web3 v3 JSON file, use `keystore_v3_recover.py`.
5. Keep all backup files, password candidates and recovered keys off GitHub and off third-party services.


## 24/7 local supervisor (Android / Linux / PC)

`continuous_worker.py` is a long-running local supervisor. It checks a local folder for wallet JSON backups, tests only the explicit password candidates in a local text file, records a checkpoint per wallet, and repeats on a timer. It supports both legacy presale backups and standard Web3 v3 keystores. No wallet, password, or recovered key is sent to GitHub or any server.

### Setup

Install Python 3.10+ and the dependencies:

```bash
python -m pip install pycryptodome "eth-hash[pycryptodome]" eth-keys
```

Create these local paths (never commit them):
- `wallet-backups/` — copies of wallet backup JSON files supplied by the wallet owner.
- `password-candidates.txt` — one genuinely remembered candidate per line.
- `recovered/` — private output folder; recovered keys are written with owner-only permissions.
- `recovery-state.json` — local progress state.

Start continuous mode:

```bash
python continuous_worker.py --wallet-dir wallet-backups --candidates password-candidates.txt --out-dir recovered --state recovery-state.json --interval 60
```

One-time test:

```bash
python continuous_worker.py --once
```

On Android, use Termux, keep the device charging, and run `termux-wake-lock` before starting the worker. Android may still stop background processes; continuous uptime requires keeping the process alive and disabling battery optimization for Termux. This is local processing, not a cloud service.

Important: the worker does not invent passwords or brute-force random private keys. It only checks owner-provided password candidates against an owner-provided encrypted backup. Without those inputs it reports that it is waiting; it cannot recover a private key from a public address alone.


## Unified local recovery console

`recovery_console.py` provides one entry point for workspace setup, diagnostics, backup discovery and the local recovery supervisor. It does not send wallet files, password candidates or private keys to Google, GitHub, or any remote server.

Install dependencies:

```bash
python -m pip install pycryptodome "eth-hash[pycryptodome]" eth-keys
```

Create a private workspace:

```bash
python recovery_console.py setup
```

Run syntax, dependency and offline unit-test checks:

```bash
python recovery_console.py doctor
```

Search folders and ZIP/TAR backups for wallet artifacts (metadata-only report):

```bash
python recovery_console.py hunt /path/to/your/backup-folder
```

Run one local recovery pass:

```bash
python recovery_console.py once
```

Run the local supervisor continuously:

```bash
python recovery_console.py watch --interval 60
```

The console creates private folders (0700 where supported) and a candidate file (0600 where supported). Add only passwords genuinely remembered by the wallet owner. The scanner report contains paths, public address fields, sizes and file hashes only; inspect the report locally because paths may reveal personal folder names.

The cloud data centers cannot derive a private key from a public address. Cloud execution is intentionally not used for secret-bearing recovery. Use the cloud only for public-chain checks or public code/test automation; keep wallet backups, password candidates and recovered keys on the owner's device.


## Wallet Forensics Intelligence (new evidence-correlation engine)

`wallet_forensics_intelligence.py` is a separate forensic analysis engine. It scans only paths explicitly supplied by the owner, traverses nested ZIP/TAR backups within strict byte/member/depth limits, identifies legacy presale and Web3 v3 keystores, checks structural consistency, groups files by public address, detects byte-identical copies by SHA-256, ranks artifacts for manual triage, and creates JSON plus a self-contained HTML report.

Run locally:

```bash
python wallet_forensics_intelligence.py /path/to/backup-folder --out forensic-report.json --html forensic-report.html
```

The priority number is a structural triage score, not a recovery probability. The report never includes encrypted seed blobs, ciphertext, MAC values, candidate passwords, plaintext seeds, or private keys. It does include local file paths, public addresses, timestamps and hashes; keep the report private. This engine does not claim to recover a key or prove wallet ownership.


## Official contact change monitor

`official_contact_change_monitor.py` watches only explicitly configured official HTTPS pages on approved organization domains. It detects newly published generic role inboxes, records the source URL and SHA-256 page hash, and excludes personal mailbox providers and person-like addresses. It never contacts anyone or sends email.

Create a local `contact-monitor-config.json`:

```json
{
  "approved_domains": ["example.org"],
  "sources": [
    "https://www.example.org/contact",
    "https://www.example.org/imprint"
  ]
}
```

Run:

```bash
python official_contact_change_monitor.py
```

The first run establishes a baseline; later runs report only newly observed role addresses. Keep config, state and reports local and private. See `OFFICIAL_CONTACT_MONITOR.md` for scope and limitations.


## Ethereum public transaction-history research

`address_history_research.py` builds an evidence-oriented history report for an address using the documented Etherscan API V2 endpoints for normal transactions, internal transactions, ERC-20 transfers and NFT transfers. It paginates results, sorts records, records block/time coverage, lists observed counterparty and contract addresses, and exports JSON, CSV and Markdown. It does not label counterparties as owners or infer control.

Install: Python 3.10+ (standard library only). Set an Etherscan API key locally; never place it in this repository:

```bash
export ETHERSCAN_API_KEY="your-key"
python address_history_research.py --address 0x2B6eD29A95753C3Ad948348e3e7b1A251080Ffb9
```

Optional: `--out report.json --csv report.csv --markdown report.md --offset 10000 --max-pages 100`. The default target is the documented case address. The API key is sent only to the configured Etherscan API endpoint. Reports contain public chain data and should be treated as research records.

The explorer API has indexing, pagination and rate-limit constraints. A successful report means the configured endpoints returned their pages within the configured limit; it does not prove that every possible event is indexed. Public transaction history cannot reveal a private key, seed phrase, password, or wallet backup. This tool is read-only and makes no blockchain transactions.


### Unified console history command

The public-chain history collector is also available through the local console:

```bash
export ETHERSCAN_API_KEY="your-key"
python recovery_console.py history
```

It writes `address-history.json`, `address-history.csv` and `address-history.md` in the current directory. Override the address and output names with `--address`, `--json-out`, `--csv-out` and `--markdown-out`. The API key remains in the local environment and is not written to reports.


## Payman Evidence Ledger — tamper-evident forensic acquisition

`evidence_ledger.py` adds a reproducible, local-only evidence acquisition layer. It scans explicitly selected folders, fingerprints files with SHA-256, identifies Ethereum presale and Web3 v3 wallet metadata, detects byte-identical copies, and traverses ZIP/TAR archives within strict file, byte, member and nesting limits. It creates:
- `evidence-report.json` — machine-readable inventory and correlation data.
- `evidence-ledger.json` — hash-chained acquisition events.
- `evidence.csv` — spreadsheet-friendly evidence index.
- `evidence-report.html` — standalone review dashboard.

Run a scan:

```bash
python evidence_ledger.py scan /path/to/owner-authorized-backups --out-dir evidence-output
```

Verify that the ledger has not been altered:

```bash
python evidence_ledger.py verify evidence-output/evidence-ledger.json
```

The ledger is tamper-evident, not a digital signature or proof of who acquired the evidence. Preserve the original media, record acquisition details independently, and store a copy of the resulting ledger in a separate trusted location. The scanner exports metadata and hashes only; wallet contents, encrypted seed blobs, passwords, seed phrases and private keys are never included. SHA-256 matching establishes byte identity, not ownership or authenticity. Python 3.10+; standard library only.
