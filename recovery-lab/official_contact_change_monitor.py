#!/usr/bin/env python3
"""Monitor newly published role-based contact emails on explicitly approved official sites.

This tool does not search for private/personal addresses, contact anyone, or send mail.
It fetches only URLs listed by the operator and accepts only role inboxes on the
same approved organization domains. First run creates a baseline; later runs
report newly observed addresses with source URL and SHA-256 evidence.
Python 3.10+, standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ROLE_WORDS = {
    "info", "information", "contact", "office", "admin", "enquiries",
    "inquiries", "press", "media", "communications", "legal", "ir",
    "investor", "investors", "support", "help", "service", "sales",
    "business", "corporate", "secretariat", "reception", "mail",
}
PERSONAL_DOMAINS = {
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.de", "outlook.com",
    "hotmail.com", "live.com", "icloud.com", "proton.me", "protonmail.com",
    "gmx.de", "web.de", "mail.com",
}
EMAIL_RE = re.compile(r"(?i)(?<![\\w.+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\\.[A-Z]{2,}(?![\\w.-])")
MAX_BYTES = 2_000_000
TIMEOUT = 15
USER_AGENT = "OfficialContactChangeMonitor/1.0 (public-page monitoring; no outreach)"


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
    def handle_data(self, data):
        self.parts.append(data)
    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            for key, value in attrs:
                if key.lower() == "href" and value and value.lower().startswith("mailto:"):
                    self.parts.append(value[7:].split("?", 1)[0])


def normalized_host(host: str) -> str:
    return (host or "").lower().strip(".").removeprefix("www.")


def is_role_address(address: str, approved_domains: set[str]) -> bool:
    local, sep, domain = address.lower().strip().partition("@")
    if not sep or domain in PERSONAL_DOMAINS:
        return False
    if not any(domain == d or domain.endswith("." + d) for d in approved_domains):
        return False
    # Deliberately exclude person-like mailboxes; only generic role inboxes pass.
    tokens = set(re.split(r"[._+\\-]", local))
    return bool(tokens & ROLE_WORDS) or local in ROLE_WORDS


def fetch_page(url: str) -> tuple[str, str]:
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"})
    with urlopen(req, timeout=TIMEOUT) as response:
        final_url = response.geturl()
        host = normalized_host(urlparse(final_url).hostname or "")
        if not host:
            raise ValueError("redirected URL has no hostname")
        data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("page exceeds 2 MB safety limit")
        charset = response.headers.get_content_charset() or "utf-8"
    return data.decode(charset, errors="replace"), final_url


def scan_source(url: str, approved_domains: set[str]) -> dict:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("only explicit HTTPS source URLs are accepted")
    source_host = normalized_host(parsed.hostname)
    if not any(source_host == d or source_host.endswith("." + d) for d in approved_domains):
        raise ValueError(f"source host {source_host} is outside approved domains")
    raw, final_url = fetch_page(url)
    final_host = normalized_host(urlparse(final_url).hostname or "")
    if not any(final_host == d or final_host.endswith("." + d) for d in approved_domains):
        raise ValueError("redirect left approved organization domains")
    parser = PageParser()
    parser.feed(raw)
    visible = html.unescape(" ".join(parser.parts) + " " + raw)
    candidates = sorted({m.lower().rstrip(".,;:") for m in EMAIL_RE.findall(visible)})
    accepted = [a for a in candidates if is_role_address(a, approved_domains)]
    return {
        "url": final_url,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        "role_emails": accepted,
    }


def load_config(path: Path) -> tuple[set[str], list[str]]:
    cfg = json.loads(path.read_text(encoding="utf-8"))
    domains = {normalized_host(x) for x in cfg.get("approved_domains", []) if x}
    urls = cfg.get("sources", [])
    if not domains or not urls:
        raise ValueError("config needs approved_domains and at least one source URL")
    return domains, urls


def run(config: Path, state_path: Path, report_path: Path) -> int:
    domains, urls = load_config(config)
    old = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    first_run = not bool(old)
    current = {}
    new_items = []
    errors = []
    for url in urls:
        try:
            item = scan_source(url, domains)
            current[item["url"]] = item
            previous = set(old.get(item["url"], {}).get("role_emails", []))
            for address in item["role_emails"]:
                if address not in previous:
                    new_items.append({"email": address, "source": item["url"],
                                      "source_sha256": item["sha256"],
                                      "first_seen": item["checked_at"]})
        except Exception as exc:
            errors.append({"source": url, "error": str(exc)})
        time.sleep(0.25)
    if current:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(current, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8")
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "baseline" if first_run else "change-detection",
        "new_role_addresses": [] if first_run else new_items,
        "pages_checked": len(current),
        "errors": errors,
        "outreach_performed": False,
        "privacy_scope": "official organization role inboxes only; personal mailboxes excluded",
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if not errors else 2


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, default=Path("contact-monitor-config.json"))
    ap.add_argument("--state", type=Path, default=Path("contact-monitor-state.json"))
    ap.add_argument("--report", type=Path, default=Path("contact-monitor-report.json"))
    args = ap.parse_args()
    try:
        raise SystemExit(run(args.config, args.state, args.report))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
