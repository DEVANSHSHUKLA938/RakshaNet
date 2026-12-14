"""
RakshaNet India 3.0 — Phase 3 (Step 21): Regional Indian edge-tts Voiceover Shorts Engine
Author: Devansh Shukla (Solo Architect, RakshaNet India)
Budget: ₹0 (Microsoft Edge Neural TTS free voices + localized Shorts scripts & SRT captions)

Generates broadcast-ready YouTube Shorts narration packages (script, voice_id, SRT captions,
SEO title/description) in 7 Indian languages without breaking existing video_worker.py.
"""

from __future__ import annotations

import asyncio
import os
import re
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List

IST = timezone(timedelta(hours=5, minutes=30))

REGIONAL_VOICES: Dict[str, Dict[str, str]] = {
    "hi": {"male": "hi-IN-MadhurNeural", "female": "hi-IN-SwaraNeural", "label": "Hindi"},
    "mr": {"male": "mr-IN-ManoharNeural", "female": "mr-IN-AarohiNeural", "label": "Marathi"},
    "ta": {"male": "ta-IN-ValluvarNeural", "female": "ta-IN-PallaviNeural", "label": "Tamil"},
    "te": {"male": "te-IN-MohanNeural", "female": "te-IN-ShrutiNeural", "label": "Telugu"},
    "gu": {"male": "gu-IN-NiranjanNeural", "female": "gu-IN-DhwaniNeural", "label": "Gujarati"},
    "bn": {"male": "bn-IN-BashkarNeural", "female": "bn-IN-TanishaaNeural", "label": "Bengali"},
    "en": {"male": "en-IN-PrabhatNeural", "female": "en-IN-NeerjaNeural", "label": "English (India)"},
}

SCRIPT_TEMPLATES: Dict[str, Dict[str, str]] = {
    "hi": {
        "hook_scam": "सावधान भारत! एक बड़ा साइबर फ्रॉड और फेक दावा तेजी से वायरल हो रहा है।",
        "hook_verified": "रक्षानेट इंडिया लाइव वेरिफिकेशन अपडेट।",
        "outro": "किसी भी स्कैम या फेक न्यूज़ से बचने के लिए तुरंत 1930 पर कॉल करें और परिवार के साथ यह वीडियो शेयर करें। रक्षानेट इंडिया — सच की ढाल।",
        "hashtags": "#RakshaNetIndia #FactCheckIndia #CyberSafetyIndia #HindiNews #Shorts",
    },
    "mr": {
        "hook_scam": "सावधान महाराष्ट्र आणि भारत! एक मोठा सायबर स्कॅम आणि खोटा दावा वेगाने व्हायरल होत आहे.",
        "hook_verified": "रक्षानेट इंडिया थेट पडताळणी अपडेट.",
        "outro": "सायबर फसवणुकीपासून वाचण्यासाठी तात्काळ 1930 वर कॉल करा आणि हा व्हिडिओ कुटुंबासोबत शेअर करा. रक्षानेट इंडिया.",
        "hashtags": "#RakshaNetIndia #MarathiNews #CyberSafetyIndia #FactCheck #Shorts",
    },
    "ta": {
        "hook_scam": "கவனம் இந்தியா! ஒரு ஆபத்தான இணைய மோசடி மற்றும் போலி செய்தி வேகமாக பரவி வருகிறது.",
        "hook_verified": "ரக்ஷாநெட் இந்தியா நேரடி உண்மை சரிபார்ப்பு.",
        "outro": "இணைய மோசடியிலிருந்து தப்பிக்க உடனே 1930 என்ற எண்ணை அழைக்கவும், இந்த வீடியோவை குடும்பத்துடன் பகிரவும். ரக்ஷாநெட் இந்தியா.",
        "hashtags": "#RakshaNetIndia #TamilNews #CyberSafetyIndia #FactCheck #Shorts",
    },
    "te": {
        "hook_scam": "అప్రమత్తం భారత్! ఒక ప్రమాదకరమైన సైబర్ మోసం మరియు నకిలీ వార్త వేగంగా వైరల్ అవుతోంది.",
        "hook_verified": "రక్షానెట్ ఇండియా లైవ్ ఫ్యాక్ట్ చెక్ అప్‌డేట్.",
        "outro": "సైబర్ మోసాల నుండి రక్షణ కోసం వెంటనే 1930 కు కాల్ చేయండి మరియు ఈ వీడియోను మీ కుటుంబంతో షేర్ చేయండి. రక్షానెట్ ఇండియా.",
        "hashtags": "#RakshaNetIndia #TeluguNews #CyberSafetyIndia #FactCheck #Shorts",
    },
    "gu": {
        "hook_scam": "સાવધાન ભારત! એક મોટો સાયબર ફ્રોડ અને ખોટો દાવો ઝડપથી વાયરલ થઈ રહ્યો છે.",
        "hook_verified": "રક્ષાનેટ ઇન્ડિયા લાઇવ ફેક્ટ-ચેક અપડેટ.",
        "outro": "સાયબર ફ્રોડથી બચવા માટે તરત 1930 પર કોલ કરો અને આ વીડિયો પરિવાર સાથે શેર કરો. રક્ષાનેટ ઇન્ડિયા.",
        "hashtags": "#RakshaNetIndia #GujaratiNews #CyberSafetyIndia #FactCheck #Shorts",
    },
    "bn": {
        "hook_scam": "সাবধান ভারত! একটি বিপজ্জনক সাইবার প্রতারণা ও ভুয়ো খবর দ্রুত ভাইরাল হচ্ছে।",
        "hook_verified": "রক্ষানেট ইন্ডিয়া লাইভ ফ্যাক্ট-চেক আপডেট।",
        "outro": "সাইবার প্রতারণা থেকে বাঁচতে অবিলম্বে 1930 নম্বরে কল করুন এবং এই ভিডিওটি পরিবারের সাথে শেয়ার করুন। রক্ষানেট ইন্ডিয়া।",
        "hashtags": "#RakshaNetIndia #BengaliNews #CyberSafetyIndia #FactCheck #Shorts",
    },
    "en": {
        "hook_scam": "Alert India! A high-risk cyber scam or fake viral narrative is spreading fast right now.",
        "hook_verified": "RakshaNet India Live Fact-Check Update.",
        "outro": "Stay safe — dial 1930 for National Cyber Crime Helpline, report at cybercrime.gov.in, and share this alert with your family. RakshaNet India.",
        "hashtags": "#RakshaNetIndia #FactCheckIndia #CyberSafetyIndia #DigitalIndia #Shorts",
    },
}


def now_ist_str() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")


def select_voice(lang: str = "hi", gender: str = "male") -> str:
    """Select an Indian neural edge-tts voice ID with safe Hindi fallback."""
    code = (lang or "hi").lower().strip()
    if code not in REGIONAL_VOICES:
        code = "hi"
    g = "female" if (gender or "").lower().strip() == "female" else "male"
    return REGIONAL_VOICES[code][g]


def _clean_text(s: str, max_len: int = 320) -> str:
    txt = re.sub(r"\s+", " ", (s or "").strip())
    return txt[:max_len]


def build_srt_subtitles(beats: List[str], sec_per_beat: int = 12) -> str:
    """Build clean 3-beat .srt subtitle text for vertical YouTube Shorts."""
    def _fmt(sec: int) -> str:
        hrs, rem = divmod(sec, 3600)
        mins, secs = divmod(rem, 60)
        return f"{hrs:02d}:{mins:02d}:{secs:02d},000"

    blocks: List[str] = []
    start = 0
    for idx, line in enumerate(beats, start=1):
        end = start + sec_per_beat
        blocks.append(f"{idx}\n{_fmt(start)} --> {_fmt(end)}\n{line.strip()}\n")
        start = end
    return "\n".join(blocks).strip() + "\n"


def build_shorts_package(
    claim_title: str,
    verdict: str,
    evidence_summary: str,
    lang: str = "hi",
    gender: str = "male",
) -> Dict[str, Any]:
    """Build a complete regional YouTube Shorts narration + caption + metadata package."""
    code = (lang or "hi").lower().strip()
    if code not in REGIONAL_VOICES:
        code = "hi"

    tpl = SCRIPT_TEMPLATES[code]
    voice_id = select_voice(code, gender=gender)
    v_upper = (verdict or "ALERT").upper().strip()
    is_risky = v_upper in ("FAKE", "SCAM", "MISLEADING", "HIGH_RISK", "ALERT", "SCAM_QR", "MALICIOUS_APK")

    hook = tpl["hook_scam"] if is_risky else tpl["hook_verified"]
    body = f"{_clean_text(claim_title, 140)}. {_clean_text(evidence_summary, 240)}"
    outro = tpl["outro"]

    beats = [hook, body, outro]
    narration_script = " ".join(beats)

    badge = f"[{v_upper}]"
    raw_title = f"{badge} {_clean_text(claim_title, 65)} #Shorts"
    youtube_title = raw_title[:98]

    youtube_description = (
        f"{badge} {_clean_text(claim_title, 180)}\n\n"
        f"Verified Summary: {_clean_text(evidence_summary, 400)}\n\n"
        f"Emergency Cyber Helpline: Call 1930 | Report: https://cybercrime.gov.in\n"
        f"Built & Maintained Solo by Devansh Shukla — RakshaNet India 3.0\n"
        f"Generated: {now_ist_str()}\n\n"
        f"{tpl['hashtags']}"
    )

    return {
        "ok": True,
        "language": code,
        "language_label": REGIONAL_VOICES[code]["label"],
        "voice_id": voice_id,
        "speech_rate": "+4%",
        "verdict": v_upper,
        "narration_script": narration_script,
        "beats": beats,
        "srt_subtitles": build_srt_subtitles(beats, sec_per_beat=12),
        "youtube_title": youtube_title,
        "youtube_description": youtube_description,
        "generated_at_ist": now_ist_str(),
    }


async def _async_synthesize_mp3(text: str, voice_id: str, out_mp3_path: str, rate: str = "+4%") -> None:
    import edge_tts
    comm = edge_tts.Communicate(text=text, voice=voice_id, rate=rate)
    await comm.save(out_mp3_path)


def synthesize_voiceover_mp3(
    package: Dict[str, Any],
    out_mp3_path: str,
) -> Dict[str, Any]:
    """Synthesize MP3 audio via free Microsoft edge-tts (graceful if edge-tts not installed)."""
    try:
        import edge_tts  # noqa: F401
    except ImportError:
        return {"ok": False, "reason": "EDGE_TTS_NOT_INSTALLED", "path": ""}

    os.makedirs(os.path.dirname(out_mp3_path) or ".", exist_ok=True)
    asyncio.run(
        _async_synthesize_mp3(
            text=package["narration_script"],
            voice_id=package["voice_id"],
            out_mp3_path=out_mp3_path,
            rate=package.get("speech_rate", "+4%"),
        )
    )
    return {
        "ok": True,
        "path": out_mp3_path,
        "voice_id": package["voice_id"],
        "language": package["language"],
    }


def _run_self_tests() -> None:
    # Test 1: Voice selection across all 7 Indian languages
    assert select_voice("hi", "male") == "hi-IN-MadhurNeural"
    assert select_voice("hi", "female") == "hi-IN-SwaraNeural"
    assert select_voice("ta", "male") == "ta-IN-ValluvarNeural"
    assert select_voice("mr", "female") == "mr-IN-AarohiNeural"
    assert select_voice("te", "female") == "te-IN-ShrutiNeural"
    assert select_voice("gu", "male") == "gu-IN-NiranjanNeural"
    assert select_voice("bn", "female") == "bn-IN-TanishaaNeural"
    assert select_voice("en", "male") == "en-IN-PrabhatNeural"

    # Test 2: Hindi Digital Arrest Short package
    pkg_hi = build_shorts_package(
        claim_title="Fake CBI Digital Arrest Video Call Scam Alert",
        verdict="SCAM",
        evidence_summary="Indian law has no Digital Arrest procedure. Never transfer money on video calls.",
        lang="hi",
        gender="male",
    )
    assert pkg_hi["ok"] is True and pkg_hi["voice_id"] == "hi-IN-MadhurNeural", pkg_hi
    assert len(pkg_hi["youtube_title"]) <= 100 and "#Shorts" in pkg_hi["youtube_title"], pkg_hi
    assert "1930" in pkg_hi["narration_script"] and "Devansh Shukla" in pkg_hi["youtube_description"], pkg_hi

    # Test 3: Tamil & Marathi regional packages
    pkg_ta = build_shorts_package("Fake UPI Cashback QR Alert", "SCAM", "QR scan always debits money.", lang="ta", gender="male")
    pkg_mr = build_shorts_package("Fake RTO Challan APK Alert", "SCAM", "Never install WhatsApp APK files.", lang="mr", gender="female")
    assert pkg_ta["voice_id"] == "ta-IN-ValluvarNeural" and "1930" in pkg_ta["narration_script"]
    assert pkg_mr["voice_id"] == "mr-IN-AarohiNeural" and "1930" in pkg_mr["narration_script"]

    # Test 4: Valid 3-block SRT subtitle format
    srt = pkg_hi["srt_subtitles"]
    assert "00:00:00,000 --> 00:00:12,000" in srt and "00:00:24,000 --> 00:00:36,000" in srt, srt

    # Test 5: Unknown language gracefully falls back to Hindi
    pkg_fb = build_shorts_package("Test Claim", "VERIFIED", "Verified official notice.", lang="xx")
    assert pkg_fb["language"] == "hi" and pkg_fb["voice_id"] == "hi-IN-MadhurNeural", pkg_fb

    print("REGIONAL_TTS_SHORTS_SELF_TESTS_5_OF_5_PASSED")


if __name__ == "__main__":
    _run_self_tests()
