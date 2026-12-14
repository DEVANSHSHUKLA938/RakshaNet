"""
RakshaNet India 3.0 — Phase 4 (Step 29): Passive OWASP Security Header & TLS Hygiene Auditor
Author: Devansh Shukla (Solo Architect, RakshaNet India)
Budget: ₹0 (100% Pure Python Stdlib — Strictly Passive Single-Request Header Audit + SSRF Guard)

Audits a website's defensive HTTP security posture (HTTPS, HSTS, CSP, X-Frame-Options,
X-Content-Type-Options, Referrer-Policy, Permissions-Policy, CORS hygiene) and generates
an A+ to F grade with concrete defensive remediation snippets. Never performs intrusive probing.
"""

from __future__ import annotations

import ipaddress
import urllib.request
from datetime import datetime, timezone, timedelta
from typing import Any, Callable, Dict, List, Tuple
from urllib.parse import urlparse

IST = timezone(timedelta(hours=5, minutes=30))

REQUIRED_HEADERS: List[Tuple[str, int, str, str]] = [
    (
        "strict-transport-security",
        15,
        "Missing HSTS header (allows SSL-stripping downgrade attacks)",
        "Add header: Strict-Transport-Security: max-age=31536000; includeSubDomains; preload",
    ),
    (
        "content-security-policy",
        20,
        "Missing Content-Security-Policy (increases XSS risk)",
        "Add header: Content-Security-Policy: default-src 'self'; object-src 'none'; frame-ancestors 'none'",
    ),
    (
        "x-frame-options",
        15,
        "Missing X-Frame-Options (clickjacking protection)",
        "Add header: X-Frame-Options: DENY",
    ),
    (
        "x-content-type-options",
        10,
        "Missing X-Content-Type-Options: nosniff (MIME-sniffing risk)",
        "Add header: X-Content-Type-Options: nosniff",
    ),
    (
        "referrer-policy",
        10,
        "Missing Referrer-Policy (may leak sensitive URL paths to third parties)",
        "Add header: Referrer-Policy: strict-origin-when-cross-origin",
    ),
    (
        "permissions-policy",
        10,
        "Missing Permissions-Policy (browser camera/mic/geolocation restriction)",
        "Add header: Permissions-Policy: camera=(), microphone=(), geolocation=()",
    ),
]


def now_ist_str() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")


def validate_public_target_url(url: str) -> Tuple[bool, str]:
    """
    Strictly validate that a target URL is a public http/https URL.
    Blocks localhost, internal domains, and private/loopback/link-local IP ranges (SSRF guard).
    """
    raw = (url or "").strip()
    if not raw:
        return False, "Empty URL"
    try:
        parsed = urlparse(raw)
    except Exception:
        return False, "Malformed URL"

    if parsed.scheme not in ("http", "https"):
        return False, "Only http:// and https:// URLs are allowed"

    host = (parsed.hostname or "").lower().strip(".")
    if not host:
        return False, "Missing hostname"
    if host in ("localhost", "ip6-localhost") or host.endswith((".local", ".internal", ".localhost")):
        return False, f"Blocked local/internal host: {host}"

    try:
        ip_obj = ipaddress.ip_address(host)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            return False, f"Blocked non-public IP address: {host}"
    except ValueError:
        if "." not in host:
            return False, f"Invalid public hostname: {host}"

    return True, f"{parsed.scheme}://{parsed.netloc}/"


def _score_to_grade(score: int) -> str:
    if score >= 95:
        return "A+"
    if score >= 85:
        return "A"
    if score >= 70:
        return "B"
    if score >= 55:
        return "C"
    if score >= 40:
        return "D"
    return "F"


def audit_response_headers(target_url: str, headers: Dict[str, str]) -> Dict[str, Any]:
    """Evaluate a website's passive HTTP security headers and transport posture."""
    norm = {str(k).lower().strip(): str(v).strip() for k, v in (headers or {}).items()}
    score = 0
    passed: List[str] = []
    findings: List[Dict[str, str]] = []

    # 1. HTTPS Transport Check (+20)
    if target_url.lower().startswith("https://"):
        score += 20
        passed.append("HTTPS transport enabled")
    else:
        findings.append({
            "severity": "HIGH",
            "issue": "Site served over unencrypted HTTP",
            "remediation": "Enable TLS/SSL (e.g., Let's Encrypt / Cloudflare SSL) and redirect all HTTP traffic to HTTPS.",
        })

    # 2. Core OWASP Defensive Headers (+80 total)
    for hdr_name, weight, issue_msg, fix_msg in REQUIRED_HEADERS:
        val = norm.get(hdr_name, "")
        if hdr_name == "x-content-type-options":
            ok = val.lower() == "nosniff"
        else:
            ok = bool(val)

        if ok:
            score += weight
            passed.append(f"{hdr_name} present")
        else:
            findings.append({
                "severity": "HIGH" if weight >= 15 else "MEDIUM",
                "issue": issue_msg,
                "remediation": fix_msg,
            })

    # 3. Advisory Hygiene Checks (CORS wildcard & server banner leakage)
    if norm.get("access-control-allow-origin") == "*":
        score = max(0, score - 10)
        findings.append({
            "severity": "MEDIUM",
            "issue": "Wildcard CORS header (Access-Control-Allow-Origin: *) detected",
            "remediation": "Restrict Access-Control-Allow-Origin to trusted frontend origins on authenticated endpoints.",
        })

    if "x-powered-by" in norm:
        score = max(0, score - 5)
        findings.append({
            "severity": "LOW",
            "issue": f"Technology banner exposed via X-Powered-By ({norm['x-powered-by'][:40]})",
            "remediation": "Remove X-Powered-By header to reduce framework fingerprinting.",
        })

    final_score = max(0, min(score, 100))
    return {
        "ok": True,
        "target_url": target_url,
        "security_score": final_score,
        "grade": _score_to_grade(final_score),
        "passed_checks": passed,
        "findings": findings,
        "audited_at_ist": now_ist_str(),
    }


def _default_fetch_headers(url: str, timeout: int = 10) -> Dict[str, str]:
    req = urllib.request.Request(
        url,
        method="HEAD",
        headers={"User-Agent": "RakshaNet-India-PassiveHeaderAudit/3.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return dict(resp.headers.items())


def scan_website_headers(
    url: str,
    header_fetcher: Callable[[str, int], Dict[str, str]] = _default_fetch_headers,
) -> Dict[str, Any]:
    """Validate URL (SSRF-safe), fetch root headers passively, and return OWASP audit report."""
    ok, normalized_or_err = validate_public_target_url(url)
    if not ok:
        return {
            "ok": False,
            "error": normalized_or_err,
            "target_url": url,
            "audited_at_ist": now_ist_str(),
        }
    try:
        hdrs = header_fetcher(normalized_or_err, 10)
    except Exception as exc:
        return {
            "ok": False,
            "error": f"Unable to fetch headers: {type(exc).__name__}",
            "target_url": normalized_or_err,
            "audited_at_ist": now_ist_str(),
        }
    return audit_response_headers(normalized_or_err, hdrs)


def format_owasp_report(audit: Dict[str, Any]) -> str:
    """Format a clean executive OWASP passive header audit report."""
    if not audit.get("ok"):
        return f"OWASP Audit Blocked/Failed: {audit.get('error', 'Unknown error')}"

    lines = [
        "=== RAKSHANET INDIA 3.0 — PASSIVE OWASP SECURITY HEADER AUDIT ===",
        f"Target URL : {audit['target_url']}",
        f"Grade      : {audit['grade']} ({audit['security_score']}/100)",
        f"Audited At : {audit['audited_at_ist']}",
    ]
    if audit.get("findings"):
        lines.append("\nRecommended Defensive Fixes:")
        for idx, f in enumerate(audit["findings"], start=1):
            lines.append(f"  {idx}. [{f['severity']}] {f['issue']}")
            lines.append(f"     Fix: {f['remediation']}")
    else:
        lines.append("\nAll core OWASP passive security headers are properly configured!")
    lines.append("\nGenerated by RakshaNet India 3.0 — Solo Architect: Devansh Shukla")
    return "\n".join(lines)


def _run_self_tests() -> None:
    # Test 1: Hardened HTTPS website -> Grade A+, score 100
    strong_headers = {
        "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
        "Content-Security-Policy": "default-src 'self'",
        "X-Frame-Options": "DENY",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "camera=(), microphone=()",
    }
    r1 = audit_response_headers("https://example.org/", strong_headers)
    assert r1["grade"] == "A+" and r1["security_score"] == 100 and not r1["findings"], r1

    # Test 2: Weak HTTP website with wildcard CORS -> Grade F with remediation fixes
    weak_headers = {"Access-Control-Allow-Origin": "*", "X-Powered-By": "PHP/7.4"}
    r2 = audit_response_headers("http://insecure-demo.example/", weak_headers)
    assert r2["grade"] == "F" and r2["security_score"] < 20 and len(r2["findings"]) >= 7, r2

    # Test 3: SSRF guard strictly blocks localhost, private IPs, and cloud metadata IPs
    for bad in ("http://127.0.0.1:8000/", "http://169.254.169.254/latest/meta-data/", "http://localhost/admin", "http://10.0.0.1/"):
        ok, _ = validate_public_target_url(bad)
        assert ok is False, f"SSRF guard failed to block {bad}"

    # Test 4: scan_website_headers with mock fetcher
    r4 = scan_website_headers("https://devanshshukla938.github.io/RakshaNet/", header_fetcher=lambda u, t: strong_headers)
    assert r4["ok"] is True and r4["grade"] == "A+", r4

    # Test 5: Executive remediation report formatting
    rep = format_owasp_report(r2)
    assert "Grade      : F" in rep and "Strict-Transport-Security" in rep and "Devansh Shukla" in rep, rep

    print("OWASP_LITE_SCANNER_SELF_TESTS_5_OF_5_PASSED")


if __name__ == "__main__":
    _run_self_tests()
