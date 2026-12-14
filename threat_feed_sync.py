"""
RakshaNet India 3.0 — Phase 2 (Step 18): Live Threat-Feed Auto-Sync Engine
Author: Devansh Shukla (Solo Architect, RakshaNet India)
Budget: ₹0 (Free Public Feeds: URLHaus, OpenPhish, CERT-In RSS -> GitHub Pages & DNS Blocklist)

Fetches fresh malware/phishing domains and Indian CERT-In advisories every 6 hours,
filters out protected legitimate domains, and writes:
  - docs/blocklist.json      (Structured JSON for Website Hub, Chrome Extension v2, /api/blocklist)
  - docs/dns_blocklist.txt   (AdGuard / Private DNS blocklist format: ||domain^)
"""

from __future__ import annotations

import html
import ipaddress
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone, timedelta
from typing import Any, Callable, Dict, List, Set, Tuple
from urllib.parse import urlparse

IST = timezone(timedelta(hours=5, minutes=30))

ALLOWED_FEED_HOSTS = {
    "urlhaus.abuse.ch",
    "openphish.com",
    "www.cert-in.org.in",
}

FEED_URLS = {
    "urlhaus": "https://urlhaus.abuse.ch/downloads/text_recent/",
    "openphish": "https://openphish.com/feed.txt",
    "cert_in_rss": "https://www.cert-in.org.in/rss.xml",
}

MAX_BLOCKLIST_DOMAINS = 5000
MAX_FEED_BYTES = 4 * 1024 * 1024  # 4 MB per feed safety cap

# Never allow critical legitimate domains or Indian government/banking roots into the blocklist
PROTECTED_SAFE_DOMAINS: Set[str] = {
    "google.com", "googleapis.com", "googleusercontent.com", "gstatic.com",
    "github.com", "github.io", "githubusercontent.com",
    "youtube.com", "youtu.be", "whatsapp.com", "telegram.org", "t.me",
    "cloudflare.com", "workers.dev", "onrender.com", "supabase.co",
    "microsoft.com", "apple.com", "amazon.in", "amazon.com", "flipkart.com",
    "facebook.com", "instagram.com", "x.com", "twitter.com", "linkedin.com",
    "gov.in", "nic.in", "rbi.org.in", "npci.org.in", "cert-in.org.in",
    "cybercrime.gov.in", "sancharsaathi.gov.in", "uidai.gov.in",
    "sbi.co.in", "onlinesbi.sbi", "hdfcbank.com", "icicibank.com",
    "axisbank.com", "kotak.com", "paytm.com", "phonepe.com",
    "bit.ly", "tinyurl.com", "localhost",
}

_RE_VALID_DOMAIN = re.compile(
    r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$"
)
_RE_RSS_ITEM = re.compile(r"<item\b[^>]*>(.*?)</item>", re.IGNORECASE | re.DOTALL)


def now_ist_str() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")


def is_protected_domain(domain: str) -> bool:
    """Return True if domain or its parent root is in the protected safe allowlist."""
    d = domain.lower().strip(".")
    if not d:
        return True
    for safe in PROTECTED_SAFE_DOMAINS:
        if d == safe or d.endswith("." + safe):
            return True
    return False


def extract_safe_malicious_domain(raw_line: str) -> str:
    """Normalize a URL or hostname line into a validated malicious domain, or '' if skipped."""
    line = (raw_line or "").strip()
    if not line or line.startswith("#") or line.startswith("//"):
        return ""
    candidate = line if "://" in line else f"http://{line}"
    try:
        parsed = urlparse(candidate)
        host = (parsed.hostname or "").lower().strip(".")
    except Exception:
        return ""

    if not host or host in ("localhost", "0.0.0.0"):
        return ""
    # Skip raw IP addresses in DNS domain blocklist
    try:
        ipaddress.ip_address(host)
        return ""
    except ValueError:
        pass

    if not _RE_VALID_DOMAIN.match(host):
        return ""
    if is_protected_domain(host):
        return ""
    return host


def parse_url_feed_domains(raw_text: str, limit: int = MAX_BLOCKLIST_DOMAINS) -> List[str]:
    """Extract deduplicated malicious domains from URLHaus/OpenPhish line-based text feeds."""
    seen: Set[str] = set()
    ordered: List[str] = []
    for line in (raw_text or "").splitlines():
        dom = extract_safe_malicious_domain(line)
        if dom and dom not in seen:
            seen.add(dom)
            ordered.append(dom)
            if len(ordered) >= limit:
                break
    return ordered


def _extract_xml_tag(block: str, tag: str) -> str:
    m = re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}>", block, re.IGNORECASE | re.DOTALL)
    if not m:
        return ""
    val = m.group(1).strip()
    val = re.sub(r"^<!\[CDATA\[(.*?)\]\]>$", r"\1", val, flags=re.DOTALL).strip()
    return html.unescape(re.sub(r"\s+", " ", val))


def parse_cert_in_rss(xml_text: str, limit: int = 10) -> List[Dict[str, str]]:
    """XXE-safe regex parser for CERT-In RSS advisories."""
    advisories: List[Dict[str, str]] = []
    for item_xml in _RE_RSS_ITEM.findall(xml_text or ""):
        title = _extract_xml_tag(item_xml, "title")
        link = _extract_xml_tag(item_xml, "link")
        pub_date = _extract_xml_tag(item_xml, "pubDate")
        if title:
            advisories.append({"title": title[:220], "link": link[:300], "pub_date": pub_date[:80]})
            if len(advisories) >= limit:
                break
    return advisories


def fetch_allowlisted_feed(url: str, timeout: int = 15) -> str:
    """Fetch an HTTPS threat feed strictly from ALLOWED_FEED_HOSTS (SSRF-safe)."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() not in ALLOWED_FEED_HOSTS:
        raise ValueError(f"Blocked non-allowlisted feed URL: {url}")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "RakshaNet-India-ThreatSync/3.0 (Solo-Devansh-Shukla)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(MAX_FEED_BYTES).decode("utf-8", errors="ignore")


def build_dns_blocklist_text(domains: List[str], updated_at_ist: str) -> str:
    """Format domains into standard AdGuard / Private DNS filter syntax."""
    header = [
        "! Title: RakshaNet India 3.0 — Pan-India Phishing & Malware DNS Shield",
        "! Maintainer: Devansh Shukla (Solo Architect, RakshaNet India)",
        f"! Updated: {updated_at_ist}",
        f"! Total Domains: {len(domains)}",
        "! Sources: URLHaus (abuse.ch), OpenPhish Community, CERT-In",
        "!",
    ]
    rules = [f"||{d}^" for d in domains]
    return "\n".join(header + rules) + "\n"


def sync_threat_feeds(
    fetcher: Callable[[str], str] = fetch_allowlisted_feed,
    out_json_path: str = "docs/blocklist.json",
    out_dns_path: str = "docs/dns_blocklist.txt",
    write_files: bool = True,
) -> Dict[str, Any]:
    """Pull all allowlisted threat feeds, merge/deduplicate, and optionally write output artifacts."""
    updated_ist = now_ist_str()
    all_domains: List[str] = []
    seen: Set[str] = set()
    source_stats: Dict[str, Any] = {}
    cert_in_advisories: List[Dict[str, str]] = []

    for name in ("urlhaus", "openphish"):
        url = FEED_URLS[name]
        try:
            raw = fetcher(url)
            doms = parse_url_feed_domains(raw, limit=MAX_BLOCKLIST_DOMAINS)
            added = 0
            for d in doms:
                if d not in seen and len(all_domains) < MAX_BLOCKLIST_DOMAINS:
                    seen.add(d)
                    all_domains.append(d)
                    added += 1
            source_stats[name] = {"status": "ok", "added": added}
        except Exception as exc:
            source_stats[name] = {"status": "error", "error": type(exc).__name__}

    try:
        rss_xml = fetcher(FEED_URLS["cert_in_rss"])
        cert_in_advisories = parse_cert_in_rss(rss_xml, limit=10)
        source_stats["cert_in_rss"] = {"status": "ok", "advisories": len(cert_in_advisories)}
    except Exception as exc:
        source_stats["cert_in_rss"] = {"status": "error", "error": type(exc).__name__}

    payload: Dict[str, Any] = {
        "schema_version": "3.0",
        "maintainer": "Devansh Shukla",
        "updated_at_ist": updated_ist,
        "total_domains": len(all_domains),
        "sources": source_stats,
        "cert_in_advisories": cert_in_advisories,
        "domains": all_domains,
    }

    if write_files and all_domains:
        os.makedirs(os.path.dirname(out_json_path) or ".", exist_ok=True)
        with open(out_json_path, "w", encoding="utf-8") as jf:
            json.dump(payload, jf, indent=2, ensure_ascii=False)
        with open(out_dns_path, "w", encoding="utf-8") as df:
            df.write(build_dns_blocklist_text(all_domains, updated_ist))

    return payload


def _run_self_tests() -> None:
    # Test 1: URL feed parsing + protected safe domain exclusion
    sample_urlhaus = "\n".join([
        "# URLHaus comment",
        "http://rto-challan-pay.xyz/download.apk",
        "https://sbi-kyc-update.top/login",
        "https://www.google.com/safe",
        "https://cybercrime.gov.in/report",
        "http://192.168.1.10/local",
        "https://rto-challan-pay.xyz/duplicate",
    ])
    doms = parse_url_feed_domains(sample_urlhaus)
    assert doms == ["rto-challan-pay.xyz", "sbi-kyc-update.top"], doms

    # Test 2: CERT-In RSS XXE-safe parser
    sample_rss = (
        "<rss><channel><item><title>CIAD-2026-0042: Android Banking Trojan Alert</title>"
        "<link>https://www.cert-in.org.in/advisory/42</link>"
        "<pubDate>Mon, 14 Dec 2026 09:00:00 +0530</pubDate></item></channel></rss>"
    )
    advs = parse_cert_in_rss(sample_rss)
    assert len(advs) == 1 and "Android Banking Trojan" in advs[0]["title"], advs

    # Test 3: End-to-end sync_threat_feeds with mock fetcher (no disk write)
    def mock_fetch(u: str) -> str:
        if "urlhaus" in u:
            return sample_urlhaus
        if "openphish" in u:
            return "https://fake-pmkisan-claim.buzz/form\nhttps://onlinesbi.sbi/safe\n"
        return sample_rss

    res = sync_threat_feeds(fetcher=mock_fetch, write_files=False)
    assert res["total_domains"] == 3, res
    assert "fake-pmkisan-claim.buzz" in res["domains"] and "onlinesbi.sbi" not in res["domains"], res
    assert len(res["cert_in_advisories"]) == 1, res

    # Test 4: AdGuard / Private DNS blocklist formatting
    dns_txt = build_dns_blocklist_text(res["domains"], res["updated_at_ist"])
    assert "||rto-challan-pay.xyz^" in dns_txt and "Devansh Shukla" in dns_txt, dns_txt

    # Test 5: SSRF allowlist guard blocks untrusted URLs
    blocked = False
    try:
        fetch_allowlisted_feed("http://169.254.169.254/latest/meta-data/")
    except ValueError:
        blocked = True
    assert blocked, "SSRF guard failed to block metadata URL"

    print("THREAT_FEED_SYNC_SELF_TESTS_5_OF_5_PASSED")


if __name__ == "__main__":
    if "--live" in sys.argv:
        summary = sync_threat_feeds(write_files=True)
        print(json.dumps({
            "updated_at_ist": summary["updated_at_ist"],
            "total_domains": summary["total_domains"],
            "sources": summary["sources"],
        }, indent=2))
    else:
        _run_self_tests()
