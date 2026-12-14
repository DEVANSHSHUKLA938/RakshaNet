"""
RakshaNet India 3.0 — Phase 3 (Step 20): Multi-Language Bharat WhatsApp Bot Engine
Author: Devansh Shukla (Solo Architect, RakshaNet India)
Budget: ₹0 (Offline-First 7-Language Detector + Meta Cloud API HMAC + Voice-Note Scripts)

Supported Languages:
  - hi: Hindi       (hi-IN-SwaraNeural)
  - mr: Marathi     (mr-IN-AarohiNeural)
  - ta: Tamil       (ta-IN-PallaviNeural)
  - te: Telugu      (te-IN-ShrutiNeural)
  - gu: Gujarati    (gu-IN-DhwaniNeural)
  - bn: Bengali     (bn-IN-TanishaaNeural)
  - en: English     (en-IN-NeerjaNeural)
"""

from __future__ import annotations

import hashlib
import hmac
import re
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

import qr_ocr_shield
import scam_shield

IST = timezone(timedelta(hours=5, minutes=30))

LANGUAGE_PACKS: Dict[str, Dict[str, str]] = {
    "hi": {
        "name": "Hindi",
        "tts_voice": "hi-IN-SwaraNeural",
        "scam_badge": "🚨 सावधान! यह 100% साइबर स्कैम (धोखाधड़ी) लग रहा है",
        "suspicious_badge": "⚠️ सतर्क रहें! यह संदेश संदिग्ध (Suspicious) है",
        "safe_badge": "✅ फिलहाल कोई बड़ा स्कैम पैटर्न नहीं मिला",
        "golden_rule": "कभी भी पैसे पाने के लिए UPI PIN, OTP या QR कोड स्कैन न करें। भारत में 'डिजिटल अरेस्ट' जैसा कोई कानून नहीं होता।",
        "action_line": "तुरंत 1930 पर कॉल करें या cybercrime.gov.in और Chakshu (sancharsaathi.gov.in) पर रिपोर्ट करें।",
        "audio_scam": "सावधान! रक्षानेट इंडिया अलर्ट। यह संदेश या क्यूआर कोड एक खतरनाक साइबर फ्रॉड हो सकता है। कृपया कोई पैसा, ओटीपी या यूपीआई पिन साझा न करें, और तुरंत 1930 पर कॉल करें।",
        "audio_safe": "रक्षानेट इंडिया जांच पूरी हुई। इस संदेश में कोई बड़ा स्कैम पैटर्न नहीं मिला, लेकिन फिर भी ओटीपी या यूपीआई पिन किसी से साझा न करें।",
    },
    "mr": {
        "name": "Marathi",
        "tts_voice": "mr-IN-AarohiNeural",
        "scam_badge": "🚨 सावधान! हा सायबर फसवणुकीचा (Scam) प्रकार दिसतो आहे",
        "suspicious_badge": "⚠️ सतर्क राहा! हा संदेश संशयास्पद आहे",
        "safe_badge": "✅ सध्या कोणताही मोठा स्कॅम पॅटर्न आढळला नाही",
        "golden_rule": "पैसे मिळवण्यासाठी कधीही UPI PIN, OTP किंवा QR कोड स्कॅन करावा लागत नाही. भारतात 'डिजिटल अरेस्ट' असा कोणताही कायदा नाही.",
        "action_line": "तात्काळ 1930 वर कॉल करा किंवा cybercrime.gov.in आणि Chakshu (sancharsaathi.gov.in) वर तक्रार नोंदवा.",
        "audio_scam": "सावधान! रक्षानेट इंडिया अलर्ट. हा संदेश किंवा क्यूआर कोड सायबर फसवणूक असू शकते. कृपया पैसे, ओटीपी किंवा यूपीआय पिन शेअर करू नका आणि तात्काळ 1930 वर कॉल करा.",
        "audio_safe": "रक्षानेट इंडिया तपासणी पूर्ण झाली. कोणताही मोठा धोका आढळला नाही, तरीही ओटीपी किंवा यूपीआय पिन कोणालाही देऊ नका.",
    },
    "ta": {
        "name": "Tamil",
        "tts_voice": "ta-IN-PallaviNeural",
        "scam_badge": "🚨 எச்சரிக்கை! இது இணைய மோசடி (Cyber Scam) போல் உள்ளது",
        "suspicious_badge": "⚠️ கவனமாக இருங்கள்! இந்த செய்தி சந்தேகத்திற்குரியது",
        "safe_badge": "✅ பெரிய மோசடி அறிகுறி எதுவும் கண்டறியப்படவில்லை",
        "golden_rule": "பணம் பெற UPI PIN, OTP அல்லது QR கோட் ஸ்கேன் செய்யத் தேவையில்லை. இந்தியாவில் 'டிஜிட்டல் அரெஸ்ட்' என்ற சட்டம் இல்லை.",
        "action_line": "உடனே 1930 என்ற எண்ணிற்கு அழைக்கவும் அல்லது cybercrime.gov.in மற்றும் sancharsaathi.gov.in இல் புகார் அளிக்கவும்.",
        "audio_scam": "எச்சரிக்கை! ரக்ஷாநெட் இந்தியா அறிவிப்பு. இந்த செய்தி அல்லது கியூஆர் கோட் இணைய மோசடியாக இருக்கலாம். பணம், ஓடிபி அல்லது யூபிஐ பின் பகிர வேண்டாம். உடனே 1930 ஐ அழைக்கவும்.",
        "audio_safe": "ரக்ஷாநெட் இந்தியா சோதனை முடிந்தது. பெரிய மோசடி அறிகுறி இல்லை, ஆனால் ஓடிபி அல்லது யூபிஐ பின்னை யாரிடமும் பகிர வேண்டாம்.",
    },
    "te": {
        "name": "Telugu",
        "tts_voice": "te-IN-ShrutiNeural",
        "scam_badge": "🚨 హెచ్చరిక! ఇది సైబర్ మోసం (Scam) లాగా కనిపిస్తోంది",
        "suspicious_badge": "⚠️ జాగ్రత్త! ఈ సందేశం అనుమానాస్పదంగా ఉంది",
        "safe_badge": "✅ పెద్ద మోసం సంకేతాలు ఏవీ కనిపించలేదు",
        "golden_rule": "డబ్బు అందుకోవడానికి ఎప్పుడూ UPI PIN, OTP లేదా QR కోడ్ స్కాన్ చేయాల్సిన అవసరం లేదు. భారతదేశంలో 'డిజిటల్ అరెస్ట్' అనే చట్టం లేదు.",
        "action_line": "వెంటనే 1930 కు కాల్ చేయండి లేదా cybercrime.gov.in మరియు sancharsaathi.gov.in లో ఫిర్యాదు చేయండి.",
        "audio_scam": "హెచ్చరిక! రక్షానెట్ ఇండియా అలర్ట్. ఈ సందేశం లేదా క్యూఆర్ కోడ్ సైబర్ మోసం కావచ్చు. దయచేసి డబ్బు, ఓటీపీ లేదా యూపీఐ పిన్ ఇవ్వకండి, వెంటనే 1930 కు కాల్ చేయండి.",
        "audio_safe": "రక్షానెట్ ఇండియా తనిఖీ పూర్తయింది. పెద్ద ప్రమాదం కనిపించలేదు, అయినా ఓటీపీ లేదా యూపీఐ పిన్ ఎవరితోనూ పంచుకోకండి.",
    },
    "gu": {
        "name": "Gujarati",
        "tts_voice": "gu-IN-DhwaniNeural",
        "scam_badge": "🚨 સાવધાન! આ સાયબર ફ્રોડ (Scam) લાગી રહ્યો છે",
        "suspicious_badge": "⚠️ સાવચેત રહો! આ મેસેજ શંકાસ્પદ છે",
        "safe_badge": "✅ હાલ કોઈ મોટું સ્કેમ પેટર્ન મળ્યું નથી",
        "golden_rule": "પૈસા મેળવવા માટે ક્યારેય UPI PIN, OTP કે QR કોડ સ્કેન કરવાની જરૂર નથી. ભારતમાં 'ડિજિટલ અરેસ્ટ' જેવો કોઈ કાયદો નથી.",
        "action_line": "તરત જ 1930 પર કોલ કરો અથવા cybercrime.gov.in અને sancharsaathi.gov.in પર રિપોર્ટ કરો.",
        "audio_scam": "સાવધાન! રક્ષાનેટ ઇન્ડિયા એલર્ટ. આ મેસેજ અથવા ક્યુઆર કોડ સાયબર ફ્રોડ હોઈ શકે છે. મહેરબાની કરીને પૈસા, ઓટીપી કે યુપીઆઈ પિન શેર ન કરો અને તરત 1930 પર કોલ કરો.",
        "audio_safe": "રક્ષાનેટ ઇન્ડિયા તપાસ પૂર્ણ થઈ છે. કોઈ મોટું જોખમ નથી મળ્યું, છતાં ઓટીપી કે યુપીઆઈ પિન કોઈને આપશો નહીં.",
    },
    "bn": {
        "name": "Bengali",
        "tts_voice": "bn-IN-TanishaaNeural",
        "scam_badge": "🚨 সাবধান! এটি একটি সাইবার প্রতারণা (Scam) হতে পারে",
        "suspicious_badge": "⚠️ সতর্ক থাকুন! এই বার্তাটি সন্দেহজনক",
        "safe_badge": "✅ আপাতত কোনো বড় স্ক্যাম প্যাটার্ন পাওয়া যায়নি",
        "golden_rule": "টাকা পাওয়ার জন্য কখনোই UPI PIN, OTP বা QR কোড স্ক্যান করতে হয় না। ভারতে 'ডিজিটাল অ্যারেস্ট' বলে কোনো আইন নেই।",
        "action_line": "অবিলম্বে 1930 নম্বরে কল করুন অথবা cybercrime.gov.in এবং sancharsaathi.gov.in-এ অভিযোগ জানান।",
        "audio_scam": "সাবধান! রক্ষানেট ইন্ডিয়া অ্যালার্ট। এই বার্তা বা কিউআর কোড সাইবার প্রতারণা হতে পারে। দয়া করে টাকা, ওটিপি বা ইউপিআই পিন শেয়ার করবেন না এবং অবিলম্বে 1930 নম্বরে কল করুন।",
        "audio_safe": "রক্ষানেট ইন্ডিয়া যাচাই সম্পূর্ণ হয়েছে। বড় কোনো ঝুঁকি পাওয়া যায়নি, তবুও ওটিপি বা ইউপিআই পিন কারো সাথে শেয়ার করবেন না।",
    },
    "en": {
        "name": "English",
        "tts_voice": "en-IN-NeerjaNeural",
        "scam_badge": "🚨 HIGH-RISK CYBER SCAM DETECTED",
        "suspicious_badge": "⚠️ SUSPICIOUS MESSAGE — PROCEED WITH CAUTION",
        "safe_badge": "✅ NO MAJOR SCAM PATTERN DETECTED",
        "golden_rule": "Never enter your UPI PIN, OTP, or scan a QR code to RECEIVE money. There is NO 'Digital Arrest' under Indian law.",
        "action_line": "Call 1930 immediately or report at cybercrime.gov.in and Chakshu (sancharsaathi.gov.in).",
        "audio_scam": "Warning! RakshaNet India Alert. This message or QR code appears to be a high-risk cyber scam. Do not share OTP, UPI PIN, or transfer money. Call 1930 immediately.",
        "audio_safe": "RakshaNet India check complete. No major scam signature was found, but always verify before sharing OTP or UPI PIN.",
    },
}

_MARATHI_HINTS = re.compile(
    r"(?:आहे|नाही|तुम्ही|कृपया|पैसे|कॉल|करा|मिळवा|पाठवा|नोकरी|तक्रार|खाते|लगेच|मराठी)",
    re.UNICODE,
)
_EXPLICIT_LANG_CMD = re.compile(r"^/lang\s+(hi|mr|ta|te|gu|bn|en)\b", re.IGNORECASE)


def now_ist_str() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")


def detect_language(text: str, preferred_lang: Optional[str] = None) -> str:
    """Detect Indian language from explicit /lang command or Unicode script range."""
    raw = (text or "").strip()
    m = _EXPLICIT_LANG_CMD.match(raw)
    if m:
        return m.group(1).lower()
    if preferred_lang and preferred_lang.lower() in LANGUAGE_PACKS:
        return preferred_lang.lower()

    if re.search(r"[\u0A00-\u0A7F]", raw):
        return "pa"
    if re.search(r"[\u0C80-\u0CFF]", raw):
        return "kn"
    if re.search(r"[\u0D00-\u0D7F]", raw):
        return "ml"
    if re.search(r"[\u0B00-\u0B7F]", raw):
        return "or"
    if re.search(r"[\u0600-\u06FF]", raw):
        return "ur"
    if re.search(r"[\u0B80-\u0BFF]", raw):
        return "ta"
    if re.search(r"[\u0C00-\u0C7F]", raw):
        return "te"
    if re.search(r"[\u0A80-\u0AFF]", raw):
        return "gu"
    if re.search(r"[\u0980-\u09FF]", raw):
        return "bn"
    if re.search(r"[\u0900-\u097F]", raw):
        return "mr" if _MARATHI_HINTS.search(raw) else "hi"
    return "en"


def verify_whatsapp_signature(raw_body: bytes, signature_header: str, app_secret: str) -> bool:
    """Constant-time verification of Meta WhatsApp X-Hub-Signature-256 header."""
    if not raw_body or not signature_header or not app_secret:
        return False
    if not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(
        app_secret.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def build_multilingual_reply(text: str, preferred_lang: Optional[str] = None) -> Dict[str, Any]:
    """
    Analyze any forwarded WhatsApp text or UPI URI in <5ms and produce:
      - Localized WhatsApp text message (in Hindi/Marathi/Tamil/Telugu/Gujarati/Bengali/English)
      - Voice-note TTS voice ID + spoken audio_script for senior citizens
    """
    lang = detect_language(text, preferred_lang=preferred_lang)
    cleaned_text = _EXPLICIT_LANG_CMD.sub("", (text or "").strip()).strip()
    pack = LANGUAGE_PACKS[lang]

    upi_match = re.search(r"upi://[^\s<>'\"]+", cleaned_text, re.IGNORECASE)
    if upi_match:
        scan = qr_ocr_shield.analyze_upi_uri(upi_match.group(0))
        risk_score = scan.get("risk_score", 0)
        is_scam = scan.get("verdict") in ("SCAM_QR", "PHISHING_QR_URL")
        is_suspicious = scan.get("verdict") in ("SUSPICIOUS_QR", "SUSPICIOUS_QR_URL")
        category = scan.get("qr_type", "UPI_QR")
        red_flags = scan.get("red_flags", [])
    else:
        scan = scam_shield.analyze_scam_message(cleaned_text, language="en" if lang == "en" else "hinglish")
        risk_score = scan.get("risk_score", 0)
        is_scam = scan.get("verdict") == "SCAM"
        is_suspicious = scan.get("verdict") == "SUSPICIOUS"
        category = scan.get("category_title", "General Check")
        red_flags = scan.get("red_flags", [])

    if is_scam:
        badge = pack["scam_badge"]
        verdict = "SCAM"
        audio_script = pack["audio_scam"]
    elif is_suspicious:
        badge = pack["suspicious_badge"]
        verdict = "SUSPICIOUS"
        audio_script = pack["audio_scam"]
    else:
        badge = pack["safe_badge"]
        verdict = "LIKELY_SAFE"
        audio_script = pack["audio_safe"]

    lines = [
        f"{badge}",
        f"Risk Score: {risk_score}/100 | Type: {category}",
        f"{pack['golden_rule']}",
    ]
    if red_flags:
        lines.append("Red Flags:")
        for rf in red_flags[:4]:
            lines.append(f"• {rf}")
    if verdict in ("SCAM", "SUSPICIOUS"):
        lines.append(pack["action_line"])
    lines.append(f"🛡️ RakshaNet India ({now_ist_str()})")

    return {
        "ok": True,
        "language": lang,
        "language_name": pack["name"],
        "verdict": verdict,
        "risk_score": risk_score,
        "reply_text": "\n".join(lines),
        "tts_voice": pack["tts_voice"],
        "audio_script": audio_script,
        "raw_scan": scan,
    }


def extract_incoming_messages(webhook_payload: Dict[str, Any]) -> List[Dict[str, str]]:
    """Safely extract sender phone + message text from Meta WhatsApp Cloud API JSON."""
    extracted: List[Dict[str, str]] = []
    for entry in (webhook_payload or {}).get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value") or {}
            for msg in value.get("messages", []):
                sender = str(msg.get("from") or "").strip()
                msg_type = str(msg.get("type") or "")
                body = ""
                if msg_type == "text":
                    body = str((msg.get("text") or {}).get("body") or "").strip()
                elif msg_type in ("image", "document"):
                    body = str((msg.get(msg_type) or {}).get("caption") or "").strip()
                if sender and body:
                    extracted.append({
                        "from": sender,
                        "message_id": str(msg.get("id") or ""),
                        "text": body,
                    })
    return extracted


def handle_webhook_payload(webhook_payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Process all incoming WhatsApp Cloud API messages and return ready-to-send replies."""
    responses: List[Dict[str, Any]] = []
    for item in extract_incoming_messages(webhook_payload):
        reply = build_multilingual_reply(item["text"])
        responses.append({
            "to": item["from"],
            "in_reply_to": item["message_id"],
            "language": reply["language"],
            "verdict": reply["verdict"],
            "risk_score": reply["risk_score"],
            "tts_voice": reply["tts_voice"],
            "audio_script": reply["audio_script"],
            "whatsapp_payload": {
                "messaging_product": "whatsapp",
                "to": item["from"],
                "type": "text",
                "text": {"preview_url": False, "body": reply["reply_text"]},
            },
        })
    return responses


def _run_self_tests() -> None:
    # Test 1: 7-Language script detection
    assert detect_language("आपका आधार ब्लॉक हो जाएगा") == "hi"
    assert detect_language("तुम्ही तात्काळ पैसे पाठवा, नोकरी आहे") == "mr"
    assert detect_language("உங்கள் வங்கி கணக்கு முடக்கப்படும்") == "ta"
    assert detect_language("మీ బ్యాంకు ఖాతా బ్లాక్ అవుతుంది") == "te"
    assert detect_language("તમારું બેંક ખાતું બંધ થઈ જશે") == "gu"
    assert detect_language("আপনার ব্যাংক অ্যাকাউন্ট বন্ধ হয়ে যাবে") == "bn"
    assert detect_language("Normal English message") == "en"

    # Test 2: Hindi Digital Arrest forward
    r_hi = build_multilingual_reply(
        "CBI Mumbai Police: आपका FedEx parcel drugs के साथ पकड़ा गया है। You are under Digital Arrest, "
        "transfer Rs 50000 to RBI verification account."
    )
    assert r_hi["language"] == "hi" and r_hi["verdict"] == "SCAM" and "1930" in r_hi["reply_text"], r_hi
    assert r_hi["tts_voice"] == "hi-IN-SwaraNeural", r_hi

    # Test 3: Tamil UPI Cashback QR scam
    r_ta = build_multilingual_reply(
        "பணம் பெற ஸ்கேன் செய்க upi://pay?pa=scam@ybl&pn=PhonePe%20Cashback&am=9999&tn=Receive%20Cashback"
    )
    assert r_ta["language"] == "ta" and r_ta["verdict"] == "SCAM" and r_ta["tts_voice"] == "ta-IN-PallaviNeural", r_ta

    # Test 4: Marathi Fake Job SMS via /lang mr
    r_mr = build_multilingual_reply(
        "/lang mr Part-time job work from home! Earn ₹5000 daily by like YouTube videos, pay ₹500 registration fee."
    )
    assert r_mr["language"] == "mr" and r_mr["verdict"] == "SCAM" and r_mr["tts_voice"] == "mr-IN-AarohiNeural", r_mr

    # Test 5: Meta X-Hub-Signature-256 HMAC verification
    raw = b'{"object":"whatsapp_business_account"}'
    secret = "test_app_secret_only"
    valid_sig = "sha256=" + hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    assert verify_whatsapp_signature(raw, valid_sig, secret) is True
    assert verify_whatsapp_signature(raw, "sha256=deadbeef", secret) is False

    # Test 6: End-to-end Meta Webhook JSON handler
    sample_webhook = {
        "entry": [{
            "changes": [{
                "value": {
                    "messages": [{
                        "from": "919876543210",
                        "id": "wamid.TEST001",
                        "type": "text",
                        "text": {"body": "URGENT SBI KYC expired! Install AnyDesk and RTO Challan.apk"},
                    }]
                }
            }]
        }]
    }
    outs = handle_webhook_payload(sample_webhook)
    assert len(outs) == 1 and outs[0]["verdict"] == "SCAM" and outs[0]["to"] == "919876543210", outs

    print("WHATSAPP_BOT_SELF_TESTS_6_OF_6_PASSED")


if __name__ == "__main__":
    _run_self_tests()
