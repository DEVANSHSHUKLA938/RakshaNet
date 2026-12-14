"""
RakshaNet India 3.0 — Phase 2 (Step 16): Static Android .apk Malware & OTP-Stealer Scanner
Author: Devansh Shukla (Solo Architect, RakshaNet India)
Budget: ₹0 (100% Pure Python Stdlib Static Analysis — Never Executes Any APK)

Safely inspects Android .apk archives (ZIP + binary AXML AndroidManifest.xml + classes.dex)
to catch Indian WhatsApp banking trojans (RTO Challan, PM Kisan, Wedding Card, KYC .apk lures)
with Zip-Bomb protection and SHA-256 forensic hashing.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import zipfile
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Set, Union

IST = timezone(timedelta(hours=5, minutes=30))

MAX_APK_BYTES = 50 * 1024 * 1024       # 50 MB hard upload cap
MAX_MANIFEST_READ = 8 * 1024 * 1024    # 8 MB cap against Zip-Bomb DoS
MAX_DEX_READ = 4 * 1024 * 1024         # 4 MB safe string-scan cap

# Weighted dangerous Android permissions commonly abused by Indian OTP/Banking Trojans
DANGEROUS_PERMISSIONS: Dict[str, tuple] = {
    "android.permission.BIND_ACCESSIBILITY_SERVICE": (45, "Full screen & UPI PIN remote takeover (Accessibility abuse)"),
    "android.permission.READ_SMS": (35, "Can silently read all bank & Aadhaar OTP SMS"),
    "android.permission.RECEIVE_SMS": (35, "Can intercept incoming bank OTP SMS in real time"),
    "android.permission.SEND_SMS": (30, "Can send silent SMS / spread malware or trigger UPI SIM binding"),
    "android.permission.BIND_DEVICE_ADMIN": (35, "Blocks victim from uninstalling the malicious app"),
    "android.permission.SYSTEM_ALERT_WINDOW": (25, "Can draw fake bank/UPI login screens over real apps"),
    "android.permission.REQUEST_INSTALL_PACKAGES": (25, "Can silently install hidden secondary spyware APKs"),
    "android.permission.CALL_PHONE": (20, "Can dial hidden USSD call-forwarding codes (*21*) to hijack OTP calls"),
    "android.permission.PROCESS_OUTGOING_CALLS": (20, "Can intercept or redirect bank verification calls"),
    "android.permission.READ_CALL_LOG": (15, "Harvests call history and bank helpline calls"),
    "android.permission.READ_CONTACTS": (15, "Steals contact list to auto-forward fake APK to family/friends"),
    "android.permission.RECEIVE_BOOT_COMPLETED": (10, "Auto-restarts silently every time phone reboots"),
    "android.permission.INTERNET": (5, "Network access to exfiltrate stolen SMS/OTPs"),
}

_RE_LURE_FILENAME = re.compile(
    r"(?:rto|challan|echallan|parivahan|vahan|pm[-_ ]?kisan|wedding|shaadi|invitation|"
    r"sbi|yono|hdfc|icici|axis|kotak|kyc|aadhaar|aadhar|pan[-_ ]?update|electricity|"
    r"bijli|fastag|customer[-_ ]?care|loan[-_ ]?approve|gas[-_ ]?bill)",
    re.IGNORECASE,
)

_RE_DEX_EXFIL_MARKERS: List[tuple] = [
    (re.compile(rb"api\.telegram\.org/bot", re.IGNORECASE), 30, "Hardcoded Telegram Bot C2 exfiltration endpoint in DEX"),
    (re.compile(rb"SmsManager|getDisplayMessageBody", re.IGNORECASE), 20, "Direct SMS interception/forwarding API in DEX"),
    (re.compile(rb"AccessibilityService|performGlobalAction", re.IGNORECASE), 20, "Automated UI clicker / Accessibility takeover API in DEX"),
    (re.compile(rb"DexClassLoader|InMemoryDexClassLoader", re.IGNORECASE), 15, "Dynamic hidden payload loader (dropper behavior)"),
]


def now_ist_str() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")


def _extract_ascii_and_utf16le_strings(blob: bytes) -> str:
    """
    Extract both UTF-8/ASCII and UTF-16LE strings from Android binary AXML
    so permissions are found reliably without external libraries.
    """
    ascii_parts = re.findall(rb"[A-Za-z0-9_.\-/:]{6,}", blob)
    utf16_parts = re.findall(rb"(?:[A-Za-z0-9_.\-/:]\x00){6,}", blob)
    decoded: List[str] = []
    for p in ascii_parts:
        decoded.append(p.decode("ascii", errors="ignore"))
    for p in utf16_parts:
        decoded.append(p.decode("utf-16le", errors="ignore"))
    return "\n".join(decoded)


def scan_apk_bytes(data: bytes, filename: str = "sample.apk") -> Dict[str, Any]:
    """Statically scan raw .apk bytes without executing anything."""
    safe_name = os.path.basename(filename or "sample.apk")
    size_bytes = len(data)

    if size_bytes == 0:
        return {
            "ok": False,
            "verdict": "INVALID_APK",
            "reason": "EMPTY_FILE",
            "filename": safe_name,
            "size_bytes": 0,
            "sha256": "",
            "risk_score": 0,
            "dangerous_permissions": [],
            "red_flags": ["Empty file provided."],
            "checked_at_ist": now_ist_str(),
        }

    if size_bytes > MAX_APK_BYTES:
        return {
            "ok": False,
            "verdict": "INVALID_APK",
            "reason": "FILE_TOO_LARGE",
            "filename": safe_name,
            "size_bytes": size_bytes,
            "sha256": hashlib.sha256(data).hexdigest(),
            "risk_score": 0,
            "dangerous_permissions": [],
            "red_flags": [f"File exceeds {MAX_APK_BYTES // (1024 * 1024)} MB safety limit."],
            "checked_at_ist": now_ist_str(),
        }

    sha256_hex = hashlib.sha256(data).hexdigest()

    try:
        zf = zipfile.ZipFile(io.BytesIO(data), "r")
    except zipfile.BadZipFile:
        return {
            "ok": False,
            "verdict": "INVALID_APK",
            "reason": "NOT_A_VALID_APK_ZIP",
            "filename": safe_name,
            "size_bytes": size_bytes,
            "sha256": sha256_hex,
            "risk_score": 0,
            "dangerous_permissions": [],
            "red_flags": ["File is corrupted or not a valid Android .apk archive."],
            "checked_at_ist": now_ist_str(),
        }

    with zf:
        entries = zf.namelist()
        if "AndroidManifest.xml" not in entries:
            return {
                "ok": False,
                "verdict": "INVALID_APK",
                "reason": "MISSING_ANDROID_MANIFEST",
                "filename": safe_name,
                "size_bytes": size_bytes,
                "sha256": sha256_hex,
                "risk_score": 0,
                "dangerous_permissions": [],
                "red_flags": ["Archive is missing AndroidManifest.xml."],
                "checked_at_ist": now_ist_str(),
            }

        risk_score = 0
        red_flags: List[str] = []
        found_perms: Set[str] = set()

        # 1. Inspect AndroidManifest.xml safely (bounded read)
        with zf.open("AndroidManifest.xml", "r") as mf:
            manifest_blob = mf.read(MAX_MANIFEST_READ)
        manifest_text = _extract_ascii_and_utf16le_strings(manifest_blob)

        for perm, (weight, desc) in DANGEROUS_PERMISSIONS.items():
            short_perm = perm.split(".")[-1]
            if perm in manifest_text or short_perm in manifest_text:
                found_perms.add(perm)
                risk_score += weight
                if weight >= 10:
                    red_flags.append(f"{short_perm}: {desc}")

        # 2. High-risk OTP-Stealer combo booster
        has_sms = (
            "android.permission.READ_SMS" in found_perms
            or "android.permission.RECEIVE_SMS" in found_perms
        )
        has_exfil_or_takeover = (
            "android.permission.INTERNET" in found_perms
            or "android.permission.SEND_SMS" in found_perms
            or "android.permission.BIND_ACCESSIBILITY_SERVICE" in found_perms
        )
        if has_sms and has_exfil_or_takeover:
            risk_score += 20
            red_flags.append("CRITICAL COMBO: SMS/OTP interception + network/takeover capability (Banking Trojan profile)")

        # 3. Embedded secondary .apk dropper check inside assets/ or res/
        nested_apks = [e for e in entries if e.lower().endswith(".apk")]
        if nested_apks:
            risk_score += 35
            red_flags.append(f"Hidden nested APK dropper inside archive: {', '.join(nested_apks[:3])}")

        # 4. Indian scam lure filename check
        if _RE_LURE_FILENAME.search(safe_name):
            risk_score += 15
            red_flags.append(f"Filename matches high-risk Indian WhatsApp scam lure pattern ({safe_name})")

        # 5. Lightweight static DEX string scan (bounded read)
        dex_entries = [e for e in entries if e.endswith(".dex")][:2]
        for dex_name in dex_entries:
            with zf.open(dex_name, "r") as df:
                dex_blob = df.read(MAX_DEX_READ)
            for rx, weight, reason in _RE_DEX_EXFIL_MARKERS:
                if rx.search(dex_blob):
                    risk_score += weight
                    red_flags.append(reason)

        final_score = min(risk_score, 100)
        if final_score >= 65:
            verdict = "MALICIOUS_APK"
            severity = "CRITICAL" if final_score >= 85 else "HIGH"
            advice = (
                "IS .APK KO BILKUL INSTALL MAT KARO! Agar galti se install ho gaya hai to "
                "turant Phone Airplane Mode par dalo, app uninstall karo, bank passwords/UPI PIN badlo, aur 1930 par call karo."
            )
        elif final_score >= 30:
            verdict = "SUSPICIOUS_APK"
            severity = "MEDIUM"
            advice = (
                "Ye .apk suspicious lag raha hai — WhatsApp/SMS se aayi unknown APK files install mat karo. "
                "Sirf official Google Play Store se hi app download karein."
            )
        else:
            verdict = "LOW_RISK_APK"
            severity = "LOW"
            advice = (
                "Koi bada OTP-stealer permission nahi mila, par fir bhi unknown source se .apk install karne se bachein."
            )

        return {
            "ok": True,
            "verdict": verdict,
            "severity": severity,
            "risk_score": final_score,
            "filename": safe_name,
            "size_bytes": size_bytes,
            "sha256": sha256_hex,
            "dangerous_permissions": sorted(found_perms),
            "nested_apks": nested_apks,
            "red_flags": red_flags,
            "citizen_advice": advice,
            "helpline": {"call": "1930", "portal": "https://cybercrime.gov.in"},
            "checked_at_ist": now_ist_str(),
        }


def scan_apk_file(file_path: Union[str, os.PathLike]) -> Dict[str, Any]:
    """Read an .apk file from disk safely and perform static analysis."""
    path_str = str(file_path)
    if not os.path.isfile(path_str):
        return {
            "ok": False,
            "verdict": "INVALID_APK",
            "reason": "FILE_NOT_FOUND",
            "filename": os.path.basename(path_str),
            "size_bytes": 0,
            "sha256": "",
            "risk_score": 0,
            "dangerous_permissions": [],
            "red_flags": ["APK file not found."],
            "checked_at_ist": now_ist_str(),
        }
    if os.path.getsize(path_str) > MAX_APK_BYTES:
        return {
            "ok": False,
            "verdict": "INVALID_APK",
            "reason": "FILE_TOO_LARGE",
            "filename": os.path.basename(path_str),
            "size_bytes": os.path.getsize(path_str),
            "sha256": "",
            "risk_score": 0,
            "dangerous_permissions": [],
            "red_flags": [f"File exceeds {MAX_APK_BYTES // (1024 * 1024)} MB safety limit."],
            "checked_at_ist": now_ist_str(),
        }
    with open(path_str, "rb") as f:
        data = f.read()
    return scan_apk_bytes(data, filename=os.path.basename(path_str))


def format_apk_alert(result: Dict[str, Any]) -> str:
    """Format a clean WhatsApp/Telegram citizen warning card for an APK scan."""
    verdict = result.get("verdict", "UNKNOWN")
    badge = {
        "MALICIOUS_APK": "🚨 MALICIOUS APK — DO NOT INSTALL",
        "SUSPICIOUS_APK": "⚠️ SUSPICIOUS APK",
        "LOW_RISK_APK": "✅ LOW-RISK APK",
        "INVALID_APK": "❌ INVALID APK FILE",
    }.get(verdict, "ℹ️ APK SCAN")

    lines = [
        f"{badge} | Risk Score: {result.get('risk_score', 0)}/100",
        f"File: {result.get('filename', 'unknown.apk')}",
        f"SHA-256: {result.get('sha256', 'N/A')[:32]}...",
    ]
    if result.get("citizen_advice"):
        lines.append(f"Action: {result['citizen_advice']}")
    if result.get("red_flags"):
        lines.append("Detected Risks:")
        for rf in result["red_flags"][:6]:
            lines.append(f"  - {rf}")
    if verdict in ("MALICIOUS_APK", "SUSPICIOUS_APK"):
        lines.append("Helpline: Call 1930 | Report at https://cybercrime.gov.in")
    lines.append(f"Static Scan by RakshaNet India ({result.get('checked_at_ist', now_ist_str())})")
    return "\n".join(lines)


def _build_synthetic_apk(manifest_strings: List[str], dex_bytes: bytes = b"dex\n035\x00", extra_files: Dict[str, bytes] | None = None) -> bytes:
    """Helper for local self-tests: creates a safe in-memory ZIP mimicking an APK."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # Encode manifest strings in UTF-16LE like real Android binary AXML
        axml = b"\x03\x00\x08\x00" + b"\x00\x00".join(s.encode("utf-16le") for s in manifest_strings)
        zf.writestr("AndroidManifest.xml", axml)
        zf.writestr("classes.dex", dex_bytes)
        if extra_files:
            for name, content in extra_files.items():
                zf.writestr(name, content)
    return buf.getvalue()


def _run_self_tests() -> None:
    # Test 1: Malicious RTO Challan OTP-stealer + Accessibility + Telegram C2 + Dropper
    mal_apk = _build_synthetic_apk(
        [
            "android.permission.READ_SMS",
            "android.permission.RECEIVE_SMS",
            "android.permission.BIND_ACCESSIBILITY_SERVICE",
            "android.permission.INTERNET",
        ],
        dex_bytes=b"dex\n035\x00SmsManager https://api.telegram.org/botFAKE/sendMessage",
        extra_files={"assets/hidden_payload.apk": b"PK\x03\x04fake"},
    )
    r1 = scan_apk_bytes(mal_apk, filename="RTO_Challan_2026.apk")
    assert r1["verdict"] == "MALICIOUS_APK" and r1["risk_score"] >= 85, r1
    assert "android.permission.READ_SMS" in r1["dangerous_permissions"], r1
    assert "assets/hidden_payload.apk" in r1["nested_apks"], r1
    assert len(r1["sha256"]) == 64, r1

    # Test 2: Benign Calculator APK
    safe_apk = _build_synthetic_apk(["android.permission.VIBRATE"])
    r2 = scan_apk_bytes(safe_apk, filename="SimpleCalc.apk")
    assert r2["verdict"] == "LOW_RISK_APK" and r2["risk_score"] < 25, r2

    # Test 3: Corrupted / non-ZIP file
    r3 = scan_apk_bytes(b"this is not a zip file", filename="broken.apk")
    assert r3["verdict"] == "INVALID_APK" and r3["reason"] == "NOT_A_VALID_APK_ZIP", r3

    # Test 4: Empty file rejected safely
    r4 = scan_apk_bytes(b"", filename="empty.apk")
    assert r4["verdict"] == "INVALID_APK" and r4["reason"] == "EMPTY_FILE", r4

    # Test 5: Formatted citizen alert card has SHA-256 + 1930 + DO NOT INSTALL
    card = format_apk_alert(r1)
    assert "DO NOT INSTALL" in card and "1930" in card and r1["sha256"][:16] in card, card

    print("APK_SCANNER_SELF_TESTS_5_OF_5_PASSED")


if __name__ == "__main__":
    _run_self_tests()
