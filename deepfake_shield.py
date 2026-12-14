"""
RakshaNet India 3.0 — Phase 4 (Step 26): Deepfake Voice-Clone & Synthetic Media Forensics (BETA)
Author: Devansh Shukla (Solo Architect, RakshaNet India)
Budget: ₹0 (Pure Python Stdlib Container/C2PA Metadata + WAV Acoustic Anomaly Forensics)

Honest Forensics Note:
  No lightweight detector can guarantee 100% deepfake detection on re-compressed WhatsApp media.
  All verdicts are transparently labeled BETA and paired with India's Family Callback Protocol.
"""

from __future__ import annotations

import hashlib
import io
import math
import os
import re
import struct
import wave
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Tuple

IST = timezone(timedelta(hours=5, minutes=30))
MAX_MEDIA_BYTES = 25 * 1024 * 1024  # 25 MB upload safety cap
METADATA_SCAN_SLICE = 2 * 1024 * 1024  # Inspect first 2 MB + last 2 MB for container atoms/EXIF/C2PA

AI_GENERATOR_SIGNATURES: List[Tuple[re.Pattern, int, str]] = [
    (re.compile(rb"elevenlabs|eleven_multilingual|eleven_monolingual", re.IGNORECASE), 55, "ElevenLabs AI voice-cloning signature in file metadata"),
    (re.compile(rb"play\.ht|murf\.ai|resemble\.ai|coqui[-_ ]?tts|xtts|tortoise[-_ ]?tts|voicify", re.IGNORECASE), 50, "AI TTS / voice-cloning toolchain signature in metadata"),
    (re.compile(rb"heygen|synthesia|d-id\.com|runwayml|sora[-_ ]?openai|kling[-_ ]?ai|pikalabs|deepfacelab|faceswap", re.IGNORECASE), 55, "AI synthetic video / face-swap generator signature in metadata"),
    (re.compile(rb"midjourney|dall-?e|stable\s*diffusion|comfyui|automatic1111|firefly\s*generative", re.IGNORECASE), 45, "AI image generator signature in metadata"),
    (re.compile(rb"trainedAlgorithmicMedia|c2pa\.ai_generated|compositeWithTrainedAlgorithmicMedia", re.IGNORECASE), 55, "Official C2PA AI-generated content provenance tag detected"),
]


def now_ist_str() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")


def _scan_metadata_signatures(data: bytes) -> Tuple[int, List[str]]:
    """Scan head & tail container bytes for known AI voice/video/image generator markers."""
    head = data[:METADATA_SCAN_SLICE]
    tail = data[-METADATA_SCAN_SLICE:] if len(data) > METADATA_SCAN_SLICE else b""
    window = head + b"\n" + tail

    score = 0
    flags: List[str] = []
    for rx, weight, desc in AI_GENERATOR_SIGNATURES:
        if rx.search(window):
            score += weight
            flags.append(desc)
    return min(score, 85), flags


def analyze_wav_acoustics(data: bytes) -> Dict[str, Any]:
    """
    Lightweight acoustic heuristic check for 16-bit PCM WAV voice clips.
    Checks TTS sample-rate fingerprint and unnatural digital-zero silence floors.
    """
    try:
        with wave.open(io.BytesIO(data), "rb") as wf:
            n_channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            n_frames = wf.getnframes()
            # Read up to 10 seconds of audio for fast low-RAM analysis
            frames_to_read = min(n_frames, framerate * 10)
            raw_frames = wf.readframes(frames_to_read)
    except Exception:
        return {"is_wav": False}

    if sampwidth != 2 or not raw_frames:
        return {
            "is_wav": True,
            "sample_rate": framerate,
            "channels": n_channels,
            "duration_sec": round(n_frames / max(framerate, 1), 2),
            "acoustic_score": 0,
            "acoustic_flags": [],
        }

    total_samples = len(raw_frames) // 2
    samples = struct.unpack(f"<{total_samples}h", raw_frames[: total_samples * 2])

    exact_zeros = sum(1 for s in samples if s == 0)
    zero_ratio = exact_zeros / max(total_samples, 1)
    mean_sq = sum(s * s for s in samples) / max(total_samples, 1)
    rms = math.sqrt(mean_sq)

    acoustic_score = 0
    acoustic_flags: List[str] = []

    # TTS / Voice-cloners very frequently emit 16kHz, 22.05kHz, or 24kHz mono
    if n_channels == 1 and framerate in (16000, 22050, 24000):
        acoustic_score += 15
        acoustic_flags.append(f"Mono {framerate}Hz audio profile (common in neural TTS / voice-cloning outputs)")

    # Unnaturally clean digital-zero silence floor (real microphones have ambient noise floor)
    if zero_ratio >= 0.18 and rms > 200:
        acoustic_score += 30
        acoustic_flags.append(
            f"Unnaturally clean digital-zero silence floor ({zero_ratio * 100:.1f}% exact-zero samples — synthetic speech indicator)"
        )

    # flat_synthetic_waveform: real mic recordings always have ambient variance
    mean_val = sum(samples) / max(total_samples, 1)
    variance = sum((s - mean_val) ** 2 for s in samples[:4000]) / max(min(total_samples, 4000), 1)
    if rms > 100 and variance < 25.0:
        acoustic_score += 30
        acoustic_flags.append("Unnaturally flat/constant amplitude waveform (synthetic signal indicator)")

    return {
        "is_wav": True,
        "sample_rate": framerate,
        "channels": n_channels,
        "duration_sec": round(n_frames / max(framerate, 1), 2),
        "zero_silence_ratio": round(zero_ratio, 4),
        "rms_level": round(rms, 1),
        "acoustic_score": min(acoustic_score, 45),
        "acoustic_flags": acoustic_flags,
    }


def analyze_media_bytes(data: bytes, filename: str = "sample.wav") -> Dict[str, Any]:
    """Run BETA forensic metadata + optional WAV acoustic analysis on uploaded media bytes."""
    safe_name = os.path.basename(filename or "sample.bin")
    size_bytes = len(data)

    if size_bytes == 0:
        return {
            "ok": False,
            "verdict": "INVALID_MEDIA",
            "reason": "EMPTY_FILE",
            "filename": safe_name,
            "sha256": "",
            "risk_score": 0,
            "red_flags": ["Empty media file provided."],
            "checked_at_ist": now_ist_str(),
        }

    if size_bytes > MAX_MEDIA_BYTES:
        return {
            "ok": False,
            "verdict": "INVALID_MEDIA",
            "reason": "FILE_TOO_LARGE",
            "filename": safe_name,
            "sha256": hashlib.sha256(data).hexdigest(),
            "risk_score": 0,
            "red_flags": [f"File exceeds {MAX_MEDIA_BYTES // (1024 * 1024)} MB safety limit."],
            "checked_at_ist": now_ist_str(),
        }

    sha256_hex = hashlib.sha256(data).hexdigest()
    meta_score, meta_flags = _scan_metadata_signatures(data)

    wav_info = analyze_wav_acoustics(data) if data[:4] == b"RIFF" else {"is_wav": False}
    acoustic_score = wav_info.get("acoustic_score", 0) if wav_info.get("is_wav") else 0
    acoustic_flags = wav_info.get("acoustic_flags", []) if wav_info.get("is_wav") else []

    final_score = min(meta_score + acoustic_score, 100)
    red_flags = meta_flags + acoustic_flags

    if final_score >= 65:
        verdict = "LIKELY_SYNTHETIC_BETA"
        severity = "HIGH"
    elif final_score >= 35:
        verdict = "INCONCLUSIVE_VERIFY_MANUALLY_BETA"
        severity = "MEDIUM"
    else:
        verdict = "NO_OBVIOUS_AI_MARKERS_BETA"
        severity = "LOW"

    family_rule = (
        "AI Voice-Clone / Deepfake Bachav Rule (BETA): Agar koi voice note ya video call aapke "
        "rishtedaar ki aawaz me emergency paise maange, to turant call kaat kar unke asli saved number "
        "par callback karein aur koi personal family sawal puchein!"
    )

    return {
        "ok": True,
        "beta_notice": "BETA Forensics — WhatsApp/social compression can strip AI metadata; always verify urgent money requests manually.",
        "verdict": verdict,
        "severity": severity,
        "risk_score": final_score,
        "filename": safe_name,
        "size_bytes": size_bytes,
        "sha256": sha256_hex,
        "wav_acoustics": wav_info if wav_info.get("is_wav") else None,
        "red_flags": red_flags,
        "citizen_advice": family_rule,
        "helpline": {"call": "1930", "portal": "https://cybercrime.gov.in"},
        "checked_at_ist": now_ist_str(),
    }


def format_deepfake_alert(result: Dict[str, Any]) -> str:
    """Format a clean citizen-facing BETA Deepfake Forensics card."""
    verdict = result.get("verdict", "UNKNOWN")
    badge = {
        "LIKELY_SYNTHETIC_BETA": "🚨 LIKELY AI DEEPFAKE / VOICE-CLONE (BETA)",
        "INCONCLUSIVE_VERIFY_MANUALLY_BETA": "⚠️ INCONCLUSIVE — VERIFY MANUALLY (BETA)",
        "NO_OBVIOUS_AI_MARKERS_BETA": "✅ NO OBVIOUS AI MARKERS FOUND (BETA)",
    }.get(verdict, "ℹ️ DEEPFAKE CHECK (BETA)")

    lines = [
        f"{badge} | Forensics Score: {result.get('risk_score', 0)}/100",
        f"File: {result.get('filename', 'unknown')} | SHA-256: {result.get('sha256', '')[:24]}...",
        f"Rule: {result.get('citizen_advice', '')}",
    ]
    if result.get("red_flags"):
        lines.append("Forensic Signals:")
        for rf in result["red_flags"][:5]:
            lines.append(f"  - {rf}")
    lines.append("Emergency: Call 1930 | Report at https://cybercrime.gov.in")
    lines.append(f"RakshaNet India Deepfake Forensics BETA ({result.get('checked_at_ist', now_ist_str())})")
    return "\n".join(lines)


def _make_test_wav(sample_rate: int, samples: List[int], trailing_meta: bytes = b"") -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return buf.getvalue() + trailing_meta


def _run_self_tests() -> None:
    # Test 1: Synthetic video metadata with HeyGen + ElevenLabs + C2PA AI tag
    fake_mp4 = b"\x00\x00\x00\x18ftypmp42" + b"HeyGen Studio ElevenLabs trainedAlgorithmicMedia" + b"\x00" * 128
    r1 = analyze_media_bytes(fake_mp4, filename="viral_leader_speech.mp4")
    assert r1["verdict"] == "LIKELY_SYNTHETIC_BETA" and r1["risk_score"] >= 80, r1

    # Test 2: Synthetic 22050Hz mono WAV with dead-zero silence floor + ElevenLabs metadata
    synth_samples = ([0] * 1000) + ([5000, -5000] * 1000) + ([0] * 1000)
    fake_wav = _make_test_wav(22050, synth_samples, trailing_meta=b"LISTINFOElevenLabs")
    r2 = analyze_media_bytes(fake_wav, filename="papa_emergency_voice.wav")
    assert r2["verdict"] == "LIKELY_SYNTHETIC_BETA" and r2["wav_acoustics"]["sample_rate"] == 22050, r2

    # Test 3: Natural 44100Hz WAV with ambient room noise (no exact-zero silence, no AI tags)
    natural_samples = [((i * 137) % 1200) - 600 or 17 for i in range(4000)]
    real_wav = _make_test_wav(44100, natural_samples)
    r3 = analyze_media_bytes(real_wav, filename="family_call.wav")
    assert r3["verdict"] == "NO_OBVIOUS_AI_MARKERS_BETA" and r3["risk_score"] < 35, r3

    # Test 4: Empty bytes rejected cleanly
    r4 = analyze_media_bytes(b"", filename="empty.wav")
    assert r4["verdict"] == "INVALID_MEDIA" and r4["reason"] == "EMPTY_FILE", r4

    # Test 5: Formatted BETA alert card contains BETA, 1930, and SHA-256
    card = format_deepfake_alert(r2)
    assert "BETA" in card and "1930" in card and r2["sha256"][:16] in card, card

    print("DEEPFAKE_SHIELD_SELF_TESTS_5_OF_5_PASSED")


if __name__ == "__main__":
    _run_self_tests()
