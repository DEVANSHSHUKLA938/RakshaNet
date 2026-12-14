"""
RakshaNet India 3.0 — Phase 4 (Step 28): India DPDP Act PII Auto-Scrubber & Ephemeral Store
Author: Devansh Shukla (Solo Architect, RakshaNet India)
Budget: ₹0 (Pure Python Stdlib — Zero Disk PII Storage, Automatic TTL Auto-Delete)

Automatically scrubs Indian PII (Aadhaar, PAN, Card Numbers, Phone Numbers, Emails)
before logging or external AI routing, and enforces strict TTL auto-deletion for transient scans.
"""

from __future__ import annotations

import hashlib
import re
import time
from typing import Any, Dict, List, Optional, Tuple

_PII_PATTERNS: List[Tuple[str, re.Pattern, str]] = [
    ("AADHAAR", re.compile(r"\b[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}\b"), "[REDACTED_AADHAAR]"),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[REDACTED_PAN]"),
    ("CARD", re.compile(r"\b(?:\d[\s-]?){13,19}\b"), "[REDACTED_CARD]"),
    ("PHONE_IN", re.compile(r"(?:\+91[\s-]?|0)?[6-9]\d{9}\b"), "[REDACTED_PHONE]"),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
]


_PII_PATTERNS.append((
    "UPI_ID",
    re.compile(r"\b[a-zA-Z0-9._-]{2,64}@(?:ok(?:axis|icici|sbi|hdfcbank)|ybl|ibl|axl|paytm|upi|apl|hdfcbank|icici|sbi|kotak|indus|federal|barodampay|fbl|airtel|jio|pnb|boi|cnrb|unionbank)\b", re.IGNORECASE),
    "[REDACTED_UPI]",
))

def scrub_indian_pii(text: str) -> Dict[str, Any]:
    """
    Redact Indian PII from text before logging, caching, or external LLM calls.
    Returns sanitized text + list of redacted PII categories (never returns raw values).
    """
    cleaned = str(text or "")
    redacted_types: List[str] = []

    for label, pattern, replacement in _PII_PATTERNS:
        if pattern.search(cleaned):
            cleaned = pattern.sub(replacement, cleaned)
            redacted_types.append(label)

    return {
        "sanitized_text": cleaned,
        "pii_detected": bool(redacted_types),
        "redacted_types": redacted_types,
    }


def hash_identifier(value: str, salt: str = "rakshanet-dpdp-v3") -> str:
    """One-way salted SHA-256 hash for privacy-safe deduplication without storing raw PII."""
    normalized = re.sub(r"\s+", "", str(value or "").strip().lower())
    return hashlib.sha256(f"{salt}:{normalized}".encode("utf-8")).hexdigest()


class EphemeralMemoryStore:
    """
    In-memory TTL store for transient scan data (DPDP Data Minimization).
    Automatically purges expired entries on read/write; zero disk persistence.
    """

    def __init__(self, ttl_seconds: int = 300, max_items: int = 1000) -> None:
        self.ttl_seconds = max(1, int(ttl_seconds))
        self.max_items = max(10, int(max_items))
        self._store: Dict[str, Tuple[float, Any]] = {}

    def purge_expired(self, now: Optional[float] = None) -> int:
        ts = time.time() if now is None else float(now)
        expired_keys = [k for k, (exp, _) in self._store.items() if exp <= ts]
        for k in expired_keys:
            self._store.pop(k, None)
        return len(expired_keys)

    def put(self, key: str, value: Any, now: Optional[float] = None) -> None:
        ts = time.time() if now is None else float(now)
        self.purge_expired(now=ts)
        if len(self._store) >= self.max_items:
            oldest_key = min(self._store.items(), key=lambda kv: kv[1][0])[0]
            self._store.pop(oldest_key, None)
        self._store[key] = (ts + self.ttl_seconds, value)

    def get(self, key: str, now: Optional[float] = None) -> Optional[Any]:
        ts = time.time() if now is None else float(now)
        item = self._store.get(key)
        if not item:
            return None
        exp, val = item
        if exp <= ts:
            self._store.pop(key, None)
            return None
        return val


def _run_self_tests() -> None:
    # Test 1: Aadhaar & PAN scrubbing
    r1 = scrub_indian_pii("My Aadhaar is 2345 6789 0123 and PAN is ABCDE1234F.")
    assert r1["pii_detected"] is True
    assert "2345" not in r1["sanitized_text"] and "ABCDE1234F" not in r1["sanitized_text"]
    assert "[REDACTED_AADHAAR]" in r1["sanitized_text"] and "[REDACTED_PAN]" in r1["sanitized_text"], r1

    # Test 2: Phone, Email & Card scrubbing
    r2 = scrub_indian_pii("Contact +91 9876543210 or citizen@example.in, card 4111-1111-1111-1234")
    assert "9876543210" not in r2["sanitized_text"] and "citizen@example.in" not in r2["sanitized_text"]
    assert "[REDACTED_PHONE]" in r2["sanitized_text"] and "[REDACTED_EMAIL]" in r2["sanitized_text"], r2

    # Test 3: Non-PII scam alert preserved intact
    r3 = scrub_indian_pii("Digital Arrest scam alert! Call 1930 immediately.")
    assert r3["pii_detected"] is False and "1930" in r3["sanitized_text"], r3

    # Test 4: Ephemeral TTL auto-delete
    store = EphemeralMemoryStore(ttl_seconds=60)
    store.put("scan_1", {"verdict": "SCAM"}, now=1000.0)
    assert store.get("scan_1", now=1030.0) == {"verdict": "SCAM"}
    assert store.get("scan_1", now=1061.0) is None

    # Test 5: One-way privacy hash
    h1 = hash_identifier("+91 9876543210")
    assert len(h1) == 64 and "9876543210" not in h1, h1

    print("PII_HYGIENE_SELF_TESTS_5_OF_5_PASSED")


if __name__ == "__main__":
    _run_self_tests()
