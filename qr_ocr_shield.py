"""
RakshaNet India 3.0 — Phase 2 (Step 17): UPI QR Scam Decoder & Screenshot OCR Shield
Author: Devansh Shukla (Solo Architect, RakshaNet India)
Budget: ₹0 (Offline UPI URI Forensics + Optional OpenCV QR + Optional Tesseract OCR + scam_shield)

Decodes and audits:
  1. Indian UPI QR payloads (upi://pay, upi://collect, upi://mandate)
  2. Malicious non-UPI QR URLs (.apk lures, URL shorteners, phishing domains)
  3. WhatsApp/SMS scam screenshots via OCR -> scam_shield.analyze_scam_message()
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, unquote, urlparse

import scam_shield

IST = timezone(timedelta(hours=5, minutes=30))

_RE_FAKE_RECEIVE_LURE = re.compile(
    r"\b(?:receive|refund|cashback|reward|prize|lottery|kbc|claim|bonus|credit|olx|quikr|army|fauji|kyc|verify|verification)\b",
    re.IGNORECASE,
)
_RE_IMPERSONATED_PAYEE = re.compile(
    r"\b(?:rbi|cbi|ed|police|cyber\s*crime|customs|trai|sbi|hdfc|icici|axis|phonepe|gpay|google\s*pay|paytm|npci|bhim|pm\s*kisan|income\s*tax|uidai|aadhaar)\b",
    re.IGNORECASE,
)
_RE_RISKY_QR_URL = re.compile(
    r"(?:bit\.ly|tinyurl\.com|t\.co|cutt\.ly|rb\.gy|shorturl\.at|is\.gd|\.apk\b|\.xyz\b|\.top\b|\.tk\b|\.buzz\b)",
    re.IGNORECASE,
)


def now_ist_str() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")


def analyze_upi_uri(payload: str) -> Dict[str, Any]:
    """
    Audit a decoded QR string (UPI URI or web URL) for Indian payment fraud patterns.
    Remember NPCI Golden Rule: scanning a upi://pay QR ALWAYS DEBITS your account.
    """
    raw = (payload or "").strip()
    if not raw:
        return {
            "ok": False,
            "verdict": "INVALID_QR",
            "risk_score": 0,
            "qr_type": "EMPTY",
            "red_flags": ["Empty QR payload."],
            "checked_at_ist": now_ist_str(),
        }

    lower = raw.lower()

    # Case A: Non-UPI URL QR code (phishing / .apk download QR)
    if lower.startswith(("http://", "https://")):
        risk = 10
        flags: List[str] = []
        if _RE_RISKY_QR_URL.search(raw):
            risk += 70
            flags.append("QR points to a shortened URL, risky TLD, or direct .apk download link")
        if lower.startswith("http://"):
            risk += 15
            flags.append("Insecure unencrypted HTTP link inside QR code")
        if re.search(r"(?:kyc|login|verify|sbi|hdfc|rto|challan|refund|cashback|free)", lower):
            risk += 25
            flags.append("Phishing / banking lure keyword in QR URL")

        score = min(risk, 100)
        verdict = "PHISHING_QR_URL" if score >= 65 else ("SUSPICIOUS_QR_URL" if score >= 35 else "EXTERNAL_QR_URL")
        return {
            "ok": True,
            "verdict": verdict,
            "risk_score": score,
            "qr_type": "URL",
            "raw_payload": raw,
            "upi_fields": {},
            "red_flags": flags,
            "citizen_advice": (
                "IS QR LINK KO MAT KHOLO! Isme phishing ya fake .apk malware chhupa ho sakta hai."
                if score >= 65
                else "External website QR link hai — kholne se pehle domain carefully verify karein."
            ),
            "helpline": {"call": "1930", "portal": "https://cybercrime.gov.in"},
            "checked_at_ist": now_ist_str(),
        }

    # Case B: UPI QR payload (upi://pay, upi://collect, upi://mandate)
    if not lower.startswith("upi://"):
        # Fallback: scan arbitrary QR text via scam_shield
        text_scan = scam_shield.analyze_scam_message(raw)
        return {
            "ok": True,
            "verdict": "SCAM_QR" if text_scan.get("verdict") == "SCAM" else "TEXT_QR",
            "risk_score": text_scan.get("risk_score", 0),
            "qr_type": "TEXT",
            "raw_payload": raw,
            "upi_fields": {},
            "red_flags": text_scan.get("red_flags", []),
            "citizen_advice": text_scan.get("golden_rule", ""),
            "helpline": {"call": "1930", "portal": "https://cybercrime.gov.in"},
            "checked_at_ist": now_ist_str(),
        }

    parsed = urlparse(raw)
    action = (parsed.netloc or "").lower()  # pay | collect | mandate
    qs = {k.lower(): v for k, v in parse_qs(parsed.query).items()}

    def _get(key: str) -> str:
        vals = qs.get(key) or qs.get(key.upper()) or []
        return unquote(vals[0]).strip() if vals else ""

    pa = _get("pa")   # Payee VPA
    pn = _get("pn")   # Payee Name
    am_str = _get("am")
    tn = _get("tn")   # Transaction Note
    mc = _get("mc")   # Merchant Category Code
    cu = _get("cu") or "INR"

    amount_val: Optional[float] = None
    if am_str:
        try:
            amount_val = float(am_str.replace(",", ""))
        except ValueError:
            amount_val = None

    risk_score = 0
    red_flags: List[str] = []

    # 1. Collect or Mandate QR (auto-debit / collect trap)
    if action in ("collect", "mandate"):
        risk_score += 55
        red_flags.append(f"HIGH-RISK UPI action 'upi://{action}' — can trigger auto-debit or collect request from your bank!")

    # 2. Debit QR disguised as Receive / Refund / Cashback / OLX / Army
    combined_lure = f"{pn} {tn} {pa}"
    if _RE_FAKE_RECEIVE_LURE.search(combined_lure):
        risk_score += 60
        red_flags.append("DEBIT-AS-RECEIVE TRAP: This is a PAY (DEBIT) QR disguised as a refund/cashback/receive lure!")

    # 3. Government / Bank / UPI-App impersonation in Payee Name
    if _RE_IMPERSONATED_PAYEE.search(pn):
        risk_score += 45
        red_flags.append(f"Payee name '{pn}' impersonates a bank, government body, or UPI app")

    # 4. Pre-filled locked amount (classic OLX / Refund QR fraud)
    if amount_val is not None and amount_val > 0:
        if amount_val >= 5000 and not mc:
            risk_score += 35
            red_flags.append(f"Pre-filled high amount ₹{amount_val:,.2f} on non-merchant personal VPA ({pa})")
        elif amount_val >= 1000 and _RE_FAKE_RECEIVE_LURE.search(combined_lure):
            risk_score += 25
            red_flags.append(f"Pre-filled amount ₹{amount_val:,.2f} combined with refund/receive wording")

    # 5. Missing VPA
    if not pa or "@" not in pa:
        risk_score += 30
        red_flags.append("Missing or malformed UPI VPA (pa parameter)")

    final_score = min(risk_score, 100)
    # rto_challan_lure: catch impersonation in VPA/payee/note even in uppercase
    combined_upi = f"{pa} {pn} {tn}".lower()
    if any(w in combined_upi for w in ("challan", "rto", "traffic", "kyc", "refund", "lottery", "prize", "urgent", "fine")):
        final_score = min(100, final_score + 35)
        red_flags.append("Suspicious impersonation/urgency keyword in UPI VPA, Payee Name, or Note")
    if final_score >= 60:
        verdict = "SCAM_QR"
        severity = "CRITICAL" if final_score >= 80 else "HIGH"
        advice = (
            f"RUK JAO! Ye paise RECEIVE karne ka QR nahi hai — isse scan karke UPI PIN dalne par "
            f"tumhare account se paise DEBIT (cut) ho kar '{pa or 'unknown'}' ko chale jayenge!"
        )
    elif final_score >= 30:
        verdict = "SUSPICIOUS_QR"
        severity = "MEDIUM"
        advice = (
            f"Dhyan do: Ye QR '{pn or pa}' ko paise BHEJNE (DEBIT) ke liye hai. "
            "Agar saamne wala keh raha hai ki scan karke paise milenge, to ye 100% fraud hai."
        )
    else:
        verdict = "VERIFIED_PAYMENT_QR"
        severity = "LOW"
        advice = (
            f"Normal payment QR lag raha hai (Payee: {pn or 'Unknown'} | VPA: {pa}). "
            "Yaad rakho: QR scan sirf paise DENE ke liye hota hai, lene ke liye nahi."
        )

    return {
        "ok": True,
        "verdict": verdict,
        "severity": severity,
        "risk_score": final_score,
        "qr_type": f"UPI_{action.upper() or 'PAY'}",
        "raw_payload": raw,
        "upi_fields": {
            "action": action or "pay",
            "payee_vpa": pa,
            "payee_name": pn,
            "amount": amount_val,
            "currency": cu,
            "note": tn,
            "merchant_code": mc,
        },
        "red_flags": red_flags,
        "citizen_advice": advice,
        "helpline": {"call": "1930", "portal": "https://cybercrime.gov.in"},
        "checked_at_ist": now_ist_str(),
    }


def decode_qr_from_image(image_path: str) -> Dict[str, Any]:
    """Decode a QR code from a local image using OpenCV (zero external API cost)."""
    if not os.path.isfile(image_path):
        return {"ok": False, "reason": "FILE_NOT_FOUND", "payload": ""}
    try:
        import cv2
    except ImportError:
        return {"ok": False, "reason": "OPENCV_NOT_INSTALLED", "payload": ""}

    img = cv2.imread(image_path)
    if img is None:
        return {"ok": False, "reason": "UNREADABLE_IMAGE", "payload": ""}

    detector = cv2.QRCodeDetector()
    data, _, _ = detector.detectAndDecode(img)
    if not data:
        return {"ok": False, "reason": "NO_QR_FOUND", "payload": ""}
    return {"ok": True, "payload": data, "analysis": analyze_upi_uri(data)}


def scan_screenshot_text(ocr_text: str, language: str = "hinglish") -> Dict[str, Any]:
    """
    Audit OCR-extracted WhatsApp/SMS screenshot text using scam_shield,
    and also inspect any embedded upi:// URI found in the text.
    """
    text = (ocr_text or "").strip()
    scam_res = scam_shield.analyze_scam_message(text, language=language)

    upi_match = re.search(r"upi://[^\s<>'\"]+", text, re.IGNORECASE)
    qr_res = analyze_upi_uri(upi_match.group(0)) if upi_match else None

    combined_score = scam_res.get("risk_score", 0)
    if qr_res and qr_res.get("risk_score", 0) > combined_score:
        combined_score = qr_res["risk_score"]

    return {
        "ok": True,
        "source": "SCREENSHOT_OCR",
        "verdict": "SCAM" if combined_score >= 65 else scam_res.get("verdict", "LIKELY_SAFE"),
        "risk_score": combined_score,
        "scam_analysis": scam_res,
        "upi_qr_analysis": qr_res,
        "checked_at_ist": now_ist_str(),
    }


def scan_screenshot_image(image_path: str, language: str = "hinglish") -> Dict[str, Any]:
    """
    End-to-end local screenshot pipeline:
      1. Try decoding QR code via OpenCV.
      2. Try extracting text via pytesseract + PIL (if installed).
      3. Run scam_shield + UPI QR audit on extracted content.
    """
    if not os.path.isfile(image_path):
        return {"ok": False, "reason": "FILE_NOT_FOUND", "checked_at_ist": now_ist_str()}

    qr_out = decode_qr_from_image(image_path)
    ocr_text = ""
    ocr_status = "SKIPPED"
    try:
        from PIL import Image
        import pytesseract
        ocr_text = pytesseract.image_to_string(Image.open(image_path))
        ocr_status = "OK"
    except Exception:
        ocr_status = "TESSERACT_UNAVAILABLE"

    text_out = scan_screenshot_text(ocr_text, language=language) if ocr_text.strip() else None
    return {
        "ok": True,
        "image_path": os.path.basename(image_path),
        "qr_result": qr_out,
        "ocr_status": ocr_status,
        "ocr_scan": text_out,
        "checked_at_ist": now_ist_str(),
    }


def format_qr_alert(result: Dict[str, Any]) -> str:
    """Render a WhatsApp/Telegram-ready UPI QR warning card."""
    verdict = result.get("verdict", "UNKNOWN")
    badge = {
        "SCAM_QR": "🚨 SCAM QR CODE — DO NOT SCAN / DO NOT ENTER PIN",
        "PHISHING_QR_URL": "🚨 PHISHING QR LINK — DO NOT OPEN",
        "SUSPICIOUS_QR": "⚠️ SUSPICIOUS QR CODE",
        "VERIFIED_PAYMENT_QR": "✅ NORMAL PAYMENT QR (DEBIT ONLY)",
    }.get(verdict, "ℹ️ QR AUDIT")

    fields = result.get("upi_fields") or {}
    lines = [f"{badge} | Risk Score: {result.get('risk_score', 0)}/100"]
    if fields.get("payee_vpa"):
        lines.append(f"Payee VPA: {fields['payee_vpa']} ({fields.get('payee_name') or 'Unknown'})")
    if fields.get("amount"):
        lines.append(f"Pre-filled Amount: ₹{fields['amount']:,.2f} (WILL BE DEBITED)")
    if fields.get("note"):
        lines.append(f"Note: {fields['note']}")
    if result.get("citizen_advice"):
        lines.append(f"Action: {result['citizen_advice']}")
    if result.get("red_flags"):
        lines.append("Red Flags:")
        for rf in result["red_flags"][:5]:
            lines.append(f"  - {rf}")
    if verdict in ("SCAM_QR", "PHISHING_QR_URL", "SUSPICIOUS_QR"):
        lines.append("Helpline: Call 1930 | Report at https://cybercrime.gov.in")
    lines.append(f"Decoded by RakshaNet India ({result.get('checked_at_ist', now_ist_str())})")
    return "\n".join(lines)


def _run_self_tests() -> None:
    # Test 1: Fake Cashback/Refund upi://pay QR
    r1 = analyze_upi_uri(
        "upi://pay?pa=armyrefund99@ybl&pn=PhonePe%20Cashback&am=19999&cu=INR&tn=Receive%20Cashback%20Refund"
    )
    assert r1["verdict"] == "SCAM_QR" and r1["risk_score"] >= 85, r1
    assert r1["upi_fields"]["payee_vpa"] == "armyrefund99@ybl", r1

    # Test 2: Auto-debit UPI Mandate trap
    r2 = analyze_upi_uri("upi://mandate?pa=kycverify@okaxis&pn=KYC%20AutoPay&am=5000")
    assert r2["verdict"] == "SCAM_QR" and r2["risk_score"] >= 80, r2

    # Test 3: Phishing .apk QR URL
    r3 = analyze_upi_uri("https://bit.ly/rto-challan-2026.apk")
    assert r3["verdict"] == "PHISHING_QR_URL" and r3["risk_score"] >= 75, r3

    # Test 4: Legitimate local merchant Kirana QR
    r4 = analyze_upi_uri("upi://pay?pa=sharmakirana@okicici&pn=Sharma%20Kirana%20Store&mc=5411&cu=INR")
    assert r4["verdict"] == "VERIFIED_PAYMENT_QR" and r4["risk_score"] < 30, r4

    # Test 5: OCR Screenshot text scan -> scam_shield integration
    r5 = scan_screenshot_text(
        "CBI Mumbai Police: Your Aadhaar is linked to money laundering. "
        "You are under Digital Arrest. Transfer Rs 75,000 to RBI verification account."
    )
    assert r5["verdict"] == "SCAM" and r5["scam_analysis"]["primary_category"] == "DIGITAL_ARREST", r5

    # Test 6: Citizen alert card contains 1930, DEBIT, and Payee VPA
    card = format_qr_alert(r1)
    assert "1930" in card and "DEBIT" in card.upper() and "armyrefund99@ybl" in card, card

    print("QR_OCR_SHIELD_SELF_TESTS_6_OF_6_PASSED")


if __name__ == "__main__":
    _run_self_tests()
