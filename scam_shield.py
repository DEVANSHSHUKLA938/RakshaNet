"""
RakshaNet India 3.0 — Phase 2 (Step 15): Bharat-First 5-Second Scam Detector
Author: Devansh Shukla (Solo Architect, RakshaNet India)
Budget: ₹0 (100% Offline Deterministic Engine + Optional AI Escalation Ready)

Detects India's top high-impact cyber-fraud patterns in <5ms:
  1. DIGITAL_ARREST (Fake CBI/ED/NCB/TRAI/Police/FedEx video-call extortion)
  2. UPI_COLLECT_FRAUD (PIN/QR-to-receive, OLX army buyer, fake cashback/refund)
  3. FAKE_JOB_TASK_SMS (YouTube like/review prepaid Telegram tasks, WFH deposit)
  4. IMPERSONATION_BANK_KYC (KYC expiry, electricity cut, AnyDesk/APK malware)
  5. INVESTMENT_SCAM (Guaranteed 2x-3x stock/IPO/crypto WhatsApp groups)
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Tuple

IST = timezone(timedelta(hours=5, minutes=30))

# --- Compiled IOC Extractors ---
_RE_UPI_ID = re.compile(
    r"\b[a-zA-Z0-9._-]{2,64}@(?:okaxis|okhdfcbank|okicici|oksbi|ybl|ibl|axl|paytm|upi|apl|fbl|kotak|barodampay|idfcbank|sbi|icici|hdfcbank|airtel|jio|freecharge|sliceaxis|naviaxis)\b",
    re.IGNORECASE,
)
_RE_PHONE_IN = re.compile(r"(?:\+91[\s-]?|0)?[6-9]\d{9}\b")
_RE_URL = re.compile(r"https?://[^\s<>'\"()]+", re.IGNORECASE)
_RE_AMOUNT = re.compile(r"(?:₹|rs\.?|inr)\s?[\d,]+(?:\.\d{1,2})?", re.IGNORECASE)
_RE_SHORT_OR_RISKY_URL = re.compile(
    r"(?:bit\.ly|tinyurl\.com|t\.co|cutt\.ly|rb\.gy|shorturl\.at|is\.gd|\.xyz\b|\.top\b|\.tk\b|\.buzz\b|\.apk\b)",
    re.IGNORECASE,
)

# --- Weighted Bharat-First Scam Signature Rules ---
SCAM_RULES: Dict[str, Dict[str, Any]] = {
    "DIGITAL_ARREST": {
        "title": "Digital Arrest / Fake Police Extortion Scam",
        "hinglish_golden_rule": (
            "Bharat me 'Digital Arrest' jaisa koi kanoon nahi hota! CBI, ED, Police ya TRAI "
            "kabhi Skype/WhatsApp video call par giraftari nahi karti aur na hi 'RBI verification account' me paise mangti hai."
        ),
        "english_golden_rule": (
            "There is NO such legal procedure as 'Digital Arrest' in India. Police, CBI, ED, or TRAI "
            "never arrest citizens on video calls or demand money transfers for verification."
        ),
        "patterns": [
            (r"\bdigital\s+arrest\b", 55, "Explicit 'digital arrest' threat phrase"),
            (r"\b(?:cbi|ed|ncb|mumbai\s+police|delhi\s+police|cyber\s+crime\s+branch|narcotics|customs\s+officer|trai)\b", 28, "Law enforcement / regulator impersonation"),
            (r"\b(?:fedex|dhl|bluedart|courier|parcel).{0,45}\b(?:drugs|mdma|passport|illegal|seized|customs)\b", 40, "Fake seized drugs/illegal parcel pretext"),
            (r"\b(?:aadhaar|aadhar|pan\s+card|sim\s+card).{0,40}\b(?:money\s+laundering|linked\s+to\s+crime|blocked\s+in\s+2\s+hours|arrest\s+warrant)\b", 40, "Identity/money-laundering fear tactic"),
            (r"\b(?:skype|whatsapp\s+video|stay\s+on\s+video\s+call|do\s+not\s+disconnect|don't\s+tell\s+anyone|secret\s+investigation)\b", 30, "Isolation / continuous video surveillance tactic"),
            (r"\b(?:rbi\s+(?:safe|verification|escrow)\s+account|transfer\s+for\s+verification|refundable\s+verification|supreme\s+court\s+order)\b", 45, "Fake RBI/court verification fund transfer demand"),
            (r"\b(?:arrest\s+warrant|non[- ]bailable|fir\s+registered|jail\s+today)\b", 25, "Immediate arrest/FIR intimidation"),
        ],
    },
    "UPI_COLLECT_FRAUD": {
        "title": "UPI Collect / QR Scan / Fake Refund Scam",
        "hinglish_golden_rule": (
            "Paise RECEIVE karne ke liye kabhi UPI PIN, OTP ya QR code scan nahi karna padta! "
            "PIN sirf paise BHEJNE par lagta hai — turant request decline karo."
        ),
        "english_golden_rule": (
            "You NEVER need to enter your UPI PIN or scan a QR code to RECEIVE money. "
            "Entering a PIN always debits your account — decline immediately."
        ),
        "patterns": [
            (r"\b(?:enter|put|type)\s+(?:your\s+)?(?:upi\s+)?pin\s+(?:to\s+)?(?:receive|get|claim|refund|cashback)\b", 55, "PIN-to-receive money trap"),
            (r"\b(?:scan\s+(?:this\s+)?qr).{0,35}\b(?:receive|get|claim|refund|cashback|payment)\b", 50, "QR-scan-to-receive money trap"),
            (r"\b(?:upi\s+collect|collect\s+request|pay\s+request|approve\s+request).{0,35}\b(?:receive|refund|cashback|credit)\b", 45, "Disguised UPI collect request"),
            (r"\b(?:olx|quikr|army\s+officer|cisf|bsf|crpf|fauji).{0,45}\b(?:qr|advance|upi|token\s+money|sending\s+rs|sending\s+₹)\b", 40, "Fake Army/OLX marketplace buyer pretext"),
            (r"\b(?:cashback|lottery|kbc|lucky\s+draw|scratch\s+card|phonepe\s+reward|gpay\s+reward|paytm\s+cashback).{0,40}\b(?:claim|click|pin|qr|expire|won)\b", 35, "Fake UPI cashback/lottery lure"),
            (r"\b(?:mistakenly\s+sent|galti\s+se\s+bhej|wrongly\s+credited).{0,40}\b(?:return|refund|send\s+back|upi)\b", 30, "Fake accidental transfer refund scam"),
        ],
    },
    "FAKE_JOB_TASK_SMS": {
        "title": "Fake Part-Time Job / Telegram Prepaid Task Scam",
        "hinglish_golden_rule": (
            "Koi bhi asli company YouTube videos like karne ya Google review dene ke ₹3,000–₹8,000 roz nahi deti. "
            "Telegram 'prepaid task' ya registration fee maangne wala har offer 100% scam hai."
        ),
        "english_golden_rule": (
            "No legitimate employer pays thousands daily for liking YouTube videos or posting reviews. "
            "Never pay registration fees or join Telegram 'prepaid task' groups."
        ),
        "patterns": [
            (r"\b(?:part[- ]time\s+job|work\s+from\s+home|wfh\s+job|online\s+job|hr\s+manager|recruiter)\b", 25, "Unsolicited part-time/WFH recruitment pitch"),
            (r"\b(?:earn|income|salary|profit)\s*(?:rs\.?|₹|inr)?\s*[1-9]\d{2,4}\s*(?:to|-)\s*(?:rs\.?|₹|inr)?\s*\d{3,5}\s*(?:daily|per\s+day|/day|weekly)\b", 45, "Unrealistic daily earning promise"),
            (r"\b(?:like\s+youtube|youtube\s+videos?|subscribe\s+channel|google\s+maps?\s+review|hotel\s+rating|amazon\s+review|instagram\s+like)\b", 40, "Fake social-media like/review micro-task"),
            (r"\b(?:telegram\s+(?:task|group|receptionist|mentor)|prepaid\s+task|welfare\s+task|merchant\s+task)\b", 45, "Telegram prepaid/welfare task trap"),
            (r"\b(?:registration\s+fee|security\s+deposit|processing\s+fee|recharge\s+wallet|vip\s+upgrade)\b", 35, "Upfront fee/deposit demand"),
            (r"\b(?:wa\.me/|t\.me/|whatsapp\s+me\s+on|message\s+on\s+telegram)\b", 20, "Off-platform WhatsApp/Telegram funnel"),
        ],
    },
    "IMPERSONATION_BANK_KYC": {
        "title": "Bank KYC / Utility Disconnect / Remote-Access APK Scam",
        "hinglish_golden_rule": (
            "Bank, Bijli Board ya RTO kabhi WhatsApp par .apk file ya AnyDesk/TeamViewer install karne ko nahi kehta! "
            "Kisi bhi unknown .apk ko install mat karo aur OTP share mat karo."
        ),
        "english_golden_rule": (
            "Banks, utility providers, and RTOs never ask you to install .apk files or screen-sharing apps "
            "(AnyDesk/TeamViewer) or share OTPs to prevent account/power disconnection."
        ),
        "patterns": [
            (r"\b(?:kyc\s+(?:expired|pending|blocked|update|suspend)|pan\s+card\s+update|yono\s+blocked|netbanking\s+blocked)\b", 40, "Urgent Bank/PAN KYC suspension threat"),
            (r"\b(?:electricity\s+bill|power\s+supply|meter\s+disconnect|light\s+kat).{0,40}\b(?:tonight|9:30\s*pm|8:30\s*pm|disconnected|update\s+bill|call\s+officer)\b", 45, "Fake tonight electricity disconnection threat"),
            (r"\b(?:anydesk|teamviewer|quicksupport|rustdesk|airdroid|screen\s+share\s+app)\b", 50, "Remote-access screen-sharing app demand"),
            (r"\b(?:rto\s+challan|e-?challan|pm\s+kisan|wedding\s+card|shaadi\s+card|sbi\s+reward|indusind).{0,35}\.apk\b", 55, "Malicious Android .apk lure"),
            (r"\.apk\b", 35, "Direct Android .apk download reference"),
            (r"\b(?:share\s+(?:the\s+)?otp|tell\s+me\s+(?:the\s+)?otp|cvv|card\s+pin|atm\s+pin)\b", 45, "Direct OTP/CVV/PIN harvesting attempt"),
        ],
    },
    "INVESTMENT_SCAM": {
        "title": "Fake Stock / IPO / Crypto Guaranteed-Return Scam",
        "hinglish_golden_rule": (
            "Guaranteed 2x–3x profit ya 'institutional IPO app' ke naam par WhatsApp groups me paise mat dalo — "
            "SEBI-registered advisor kabhi WhatsApp group par guaranteed return nahi deta."
        ),
        "english_golden_rule": (
            "Avoid WhatsApp/Telegram groups promising guaranteed 2x-3x returns, upper-circuit tips, or "
            "unofficial 'institutional trading' apps."
        ),
        "patterns": [
            (r"\b(?:guaranteed\s+(?:profit|return|returns)|double\s+your\s+money|2x|3x|500%\s+return|zero\s+risk\s+profit)\b", 40, "Guaranteed unrealistic return claim"),
            (r"\b(?:institutional\s+(?:trading|account)|block\s+deal|upper\s+circuit\s+stock|vip\s+ipo\s+allotment|otc\s+trading\s+app)\b", 45, "Fake institutional trading / IPO allotment scam"),
            (r"\b(?:usdt|crypto\s+mining|forex\s+signals|binary\s+trading).{0,40}\b(?:daily\s+profit|guaranteed|deposit|withdraw\s+tax)\b", 40, "Crypto/Forex pig-butchering signal"),
            (r"\b(?:pay\s+(?:tax|commission|unlock\s+fee)\s+to\s+withdraw|withdrawal\s+frozen)\b", 45, "Withdrawal-freeze advance-fee trap"),
        ],
    },
}


def now_ist_str() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")


def extract_iocs(text: str) -> Dict[str, List[str]]:
    """Extract Indian phone numbers, UPI IDs, URLs, and rupee amounts."""
    upis = sorted(set(_RE_UPI_ID.findall(text)))
    phones = sorted(set(re.sub(r"[\s-]", "", p) for p in _RE_PHONE_IN.findall(text)))
    urls = sorted(set(_RE_URL.findall(text)))
    amounts = sorted(set(_RE_AMOUNT.findall(text)))
    return {
        "upi_ids": upis,
        "phone_numbers": phones,
        "urls": urls,
        "amounts": amounts,
    }


def analyze_scam_message(text: str, language: str = "hinglish") -> Dict[str, Any]:
    """
    Analyze any SMS, WhatsApp forward, call transcript, or URL in <5ms.
    Returns structured verdict, risk_score (0-100), primary_category, red_flags,
    extracted IOCs, and official Indian helpline actions (1930 / cybercrime.gov.in / Chakshu).
    """
    raw = (text or "").strip()
    if not raw:
        return {
            "ok": False,
            "verdict": "INVALID_INPUT",
            "risk_score": 0,
            "severity": "LOW",
            "primary_category": "NONE",
            "category_title": "No Message Provided",
            "red_flags": [],
            "iocs": {"upi_ids": [], "phone_numbers": [], "urls": [], "amounts": []},
            "golden_rule": "Please paste a message, link, or call transcript to scan.",
            "helpline": {"call": "1930", "portal": "https://cybercrime.gov.in", "chakshu": "https://sancharsaathi.gov.in"},
            "checked_at_ist": now_ist_str(),
        }

    # Optional prompt_guard hygiene (never crashes if standalone)
    cleaned = raw
    try:
        import prompt_guard
        sanitized = prompt_guard.sanitize_user_input(raw)
        if isinstance(sanitized, dict) and sanitized.get("sanitized_text"):
            cleaned = sanitized["sanitized_text"]
    except Exception:
        cleaned = raw

    iocs = extract_iocs(cleaned)
    category_scores: Dict[str, int] = {}
    category_flags: Dict[str, List[str]] = {}

    for cat, cfg in SCAM_RULES.items():
        score = 0
        flags: List[str] = []
        for pattern, weight, reason in cfg["patterns"]:
            if re.search(pattern, cleaned, re.IGNORECASE | re.DOTALL):
                score += weight
                flags.append(reason)
        if score > 0:
            category_scores[cat] = min(score, 100)
            category_flags[cat] = flags

    # Cross-cutting risk boosters (risky short links, UPI + urgency)
    extra_flags: List[str] = []
    booster = 0
    if _RE_SHORT_OR_RISKY_URL.search(cleaned):
        booster += 15
        extra_flags.append("Suspicious shortened URL, risky TLD, or .apk link detected")
    if iocs["upi_ids"] and category_scores:
        booster += 10
        extra_flags.append(f"Suspicious UPI handle present ({', '.join(iocs['upi_ids'][:3])})")

    if category_scores:
        ranked: List[Tuple[str, int]] = sorted(
            category_scores.items(), key=lambda kv: kv[1], reverse=True
        )
        primary_cat, base_score = ranked[0]
        final_score = min(base_score + booster, 100)
        red_flags = category_flags[primary_cat] + extra_flags
        cfg = SCAM_RULES[primary_cat]
        title = cfg["title"]
        golden_rule = (
            cfg["english_golden_rule"]
            if language.lower() == "en"
            else cfg["hinglish_golden_rule"]
        )
    else:
        primary_cat = "NONE"
        final_score = min(booster, 35)
        red_flags = extra_flags
        title = "No Major Scam Signature Detected"
        golden_rule = (
            "No known Indian scam pattern matched, but still verify before sharing OTP, UPI PIN, or money."
            if language.lower() == "en"
            else "Koi bada scam pattern nahi mila, par fir bhi kisi anjaan ko OTP, UPI PIN ya paise bhejne se pehle verify zaroor karein."
        )

    if final_score >= 70:
        verdict = "SCAM"
        severity = "CRITICAL" if final_score >= 85 else "HIGH"
    elif final_score >= 40:
        verdict = "SUSPICIOUS"
        severity = "MEDIUM"
    else:
        verdict = "LIKELY_SAFE"
        severity = "LOW"

    return {
        "ok": True,
        "verdict": verdict,
        "risk_score": final_score,
        "severity": severity,
        "primary_category": primary_cat,
        "category_title": title,
        "matched_categories": list(category_scores.keys()),
        "red_flags": red_flags,
        "iocs": iocs,
        "golden_rule": golden_rule,
        "helpline": {
            "call": "1930",
            "portal": "https://cybercrime.gov.in",
            "chakshu": "https://sancharsaathi.gov.in",
        },
        "checked_at_ist": now_ist_str(),
    }


def format_citizen_alert(result: Dict[str, Any]) -> str:
    """Render a clean WhatsApp/Telegram-ready citizen alert card."""
    verdict = result.get("verdict", "UNKNOWN")
    score = result.get("risk_score", 0)
    title = result.get("category_title", "")
    flags = result.get("red_flags", [])
    iocs = result.get("iocs", {})
    helpline = result.get("helpline", {})

    badge = {"SCAM": "🚨 HIGH-RISK SCAM", "SUSPICIOUS": "⚠️ SUSPICIOUS", "LIKELY_SAFE": "✅ LIKELY SAFE"}.get(
        verdict, "ℹ️ INFO"
    )

    lines = [
        f"{badge} | Risk Score: {score}/100",
        f"Category: {title}",
        f"Rule: {result.get('golden_rule', '')}",
    ]
    if flags:
        lines.append("Red Flags:")
        for fl in flags[:5]:
            lines.append(f"  - {fl}")
    if iocs.get("upi_ids"):
        lines.append(f"Detected UPI IDs: {', '.join(iocs['upi_ids'])}")
    if iocs.get("phone_numbers"):
        lines.append(f"Detected Numbers: {', '.join(iocs['phone_numbers'])}")
    if verdict in ("SCAM", "SUSPICIOUS"):
        lines.append(
            f"Immediate Action: Call {helpline.get('call', '1930')} | "
            f"Report at {helpline.get('portal', 'https://cybercrime.gov.in')} | "
            f"Report number on Chakshu ({helpline.get('chakshu', 'https://sancharsaathi.gov.in')})"
        )
    lines.append(f"Verified by RakshaNet India ({result.get('checked_at_ist', now_ist_str())})")
    return "\n".join(lines)


def _run_self_tests() -> None:
    # Test 1: Digital Arrest
    r1 = analyze_scam_message(
        "This is Mumbai Police Cyber Crime Branch. Your FedEx parcel with drugs was seized by customs. "
        "You are under digital arrest. Stay on Skype video call, do not disconnect, and transfer Rs 50,000 "
        "to RBI verification account immediately."
    )
    assert r1["verdict"] == "SCAM" and r1["primary_category"] == "DIGITAL_ARREST" and r1["risk_score"] >= 80, r1

    # Test 2: UPI Collect / OLX Army Fraud
    r2 = analyze_scam_message(
        "I am an Army officer buying your sofa on OLX. Sending ₹15,000 now — please scan this QR "
        "and enter UPI PIN to receive payment from armybuyer@ybl."
    )
    assert r2["verdict"] == "SCAM" and r2["primary_category"] == "UPI_COLLECT_FRAUD", r2
    assert "armybuyer@ybl" in r2["iocs"]["upi_ids"], r2

    # Test 3: Fake Part-Time Job / YouTube Like Telegram Task SMS
    r3 = analyze_scam_message(
        "Part-time job work from home! Earn ₹3000 to ₹8000 daily just by like YouTube videos. "
        "Join our Telegram task group https://t.me/fakejob123 and pay ₹500 registration fee."
    )
    assert r3["verdict"] == "SCAM" and r3["primary_category"] == "FAKE_JOB_TASK_SMS", r3

    # Test 4: Bank KYC + AnyDesk + APK
    r4 = analyze_scam_message(
        "URGENT: Your SBI KYC expired and YONO blocked! Install AnyDesk and download RTO Challan.apk "
        "from https://bit.ly/rto-fine-now and share the OTP with officer +91 9876543210."
    )
    assert r4["verdict"] == "SCAM" and r4["primary_category"] == "IMPERSONATION_BANK_KYC", r4
    assert "+919876543210" in r4["iocs"]["phone_numbers"], r4

    # Test 5: Safe normal Indian message
    r5 = analyze_scam_message("Beta shaam ko 7 baje ghar aa jana, dinner ready hai aur mummy bula rahi hain.")
    assert r5["verdict"] == "LIKELY_SAFE" and r5["risk_score"] < 25, r5

    # Test 6: Formatted citizen alert card has 1930 + cybercrime.gov.in
    card = format_citizen_alert(r1)
    assert "1930" in card and "cybercrime.gov.in" in card and "DIGITAL ARREST" in card.upper(), card

    print("SCAM_SHIELD_SELF_TESTS_6_OF_6_PASSED")


if __name__ == "__main__":
    _run_self_tests()
