# Official Contact Change Monitor

This utility monitors **only explicitly configured official HTTPS pages** belonging to approved organization domains. It detects newly published generic role inboxes (for example, press@, info@, legal@) and records source URLs plus SHA-256 evidence.

It deliberately excludes personal mailbox providers and person-like addresses. It does not search private databases, infer email patterns, contact anyone, or send messages.

## Configure

Create a local `contact-monitor-config.json` (do not commit it if it contains private source lists):

```json
{
  "approved_domains": ["example.org"],
  "sources": [
    "https://www.example.org/contact",
    "https://www.example.org/imprint"
  ]
}
```

Only add official organization pages you are authorized to monitor. URLs must use HTTPS and remain on an approved domain, including after redirects.

## Run

```bash
python official_contact_change_monitor.py
```

The first run establishes a baseline and reports no address as new. Subsequent runs report only newly observed role-based addresses, with the exact source URL and page hash:

- `contact-monitor-state.json` — local baseline
- `contact-monitor-report.json` — latest report

Run periodically with your own scheduler if desired. Keep state and reports private. The monitor never sends email or makes contact.

## Limits

A new address is only a candidate until a human verifies the page is genuinely controlled by the organization and the address is still published there. This is not a guarantee of deliverability or identity. No personal/direct email discovery is performed.
