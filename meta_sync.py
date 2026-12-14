"""
RakshaNet India 3.0 — Phase 3 (Step 25): Meta Facebook Page & @rakshanet_india IG Auto-Publisher
Author: Devansh Shukla (Solo Architect, RakshaNet India)
Budget: ₹0 (Official Meta Graph API v21.0 — Pure Python Stdlib)

Supports:
  1. Facebook Page feed posts (POST /{META_PAGE_ID}/feed)
  2. Instagram Business Image & Reels 2-step publish (POST /{IG_BUSINESS_ID}/media -> /media_publish)
  3. Cooldown-safe STANDBY mode when Meta keys are not yet configured
  4. Automatic access_token redaction in all error/status logs
"""

from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from typing import Any, Callable, Dict, List, Optional

IST = timezone(timedelta(hours=5, minutes=30))
GRAPH_API_BASE = "https://graph.facebook.com/v21.0"
MAX_IG_CAPTION = 2200

_RE_TOKEN_REDACT = re.compile(r"(access_token=)[^&\s\"']+", re.IGNORECASE)


def now_ist_str() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")


def redact_meta_secrets(text: str) -> str:
    """Strip any access_token value from logs or error messages."""
    return _RE_TOKEN_REDACT.sub(r"\1[REDACTED_META_TOKEN]", str(text or ""))


def get_meta_config() -> Dict[str, Any]:
    """Read Meta Graph API credentials strictly from environment variables."""
    token = os.environ.get("META_PAGE_ACCESS_TOKEN", "").strip()
    page_id = os.environ.get("META_PAGE_ID", "").strip()
    ig_id = os.environ.get("IG_BUSINESS_ID", "").strip()

    missing: List[str] = []
    if not token:
        missing.append("META_PAGE_ACCESS_TOKEN")
    if not page_id:
        missing.append("META_PAGE_ID")
    if not ig_id:
        missing.append("IG_BUSINESS_ID")

    return {
        "ready_fb": bool(token and page_id),
        "ready_ig": bool(token and ig_id),
        "token": token,
        "page_id": page_id,
        "ig_id": ig_id,
        "missing": missing,
    }


def build_meta_caption(
    headline: str,
    verdict: str,
    summary: str,
    hub_url: str = "https://devanshshukla938.github.io/RakshaNet/",
) -> str:
    """Build a crisp, 2200-char-safe Instagram/Facebook alert caption."""
    v = (verdict or "ALERT").upper().strip()
    badge = "🚨" if v in ("FAKE", "SCAM", "MALICIOUS_APK", "SCAM_QR", "HIGH_RISK") else "🛡️"
    body = (
        f"{badge} [{v}] {headline.strip()}\n\n"
        f"{summary.strip()}\n\n"
        f"📞 Cyber Fraud Helpline: Call 1930 | Report: https://cybercrime.gov.in\n"
        f"🌐 Live Defense Hub: {hub_url}\n"
        f"🛡️ RakshaNet India 3.0 — Built Solo by Devansh Shukla ({now_ist_str()})\n\n"
        f"#RakshaNetIndia #FactCheckIndia #CyberSafetyIndia #DigitalIndia #StaySafeIndia"
    )
    return body[:MAX_IG_CAPTION]


def _default_post_form(url: str, form_data: Dict[str, str], timeout: int = 15) -> Dict[str, Any]:
    if not url.startswith(GRAPH_API_BASE + "/"):
        raise ValueError("Blocked non-Meta Graph API URL")
    encoded = urllib.parse.urlencode(form_data).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=encoded,
        method="POST",
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "RakshaNet-India-MetaSync/3.0",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def publish_facebook_post(
    message: str,
    link: Optional[str] = None,
    http_post: Callable[[str, Dict[str, str], int], Dict[str, Any]] = _default_post_form,
) -> Dict[str, Any]:
    """Publish a verified alert post to the RakshaNet Facebook Page."""
    cfg = get_meta_config()
    if not cfg["ready_fb"]:
        return {
            "ok": False,
            "status": "STANDBY_AWAITING_META_KEYS",
            "missing": [k for k in ("META_PAGE_ACCESS_TOKEN", "META_PAGE_ID") if k in cfg["missing"]],
        }

    url = f"{GRAPH_API_BASE}/{cfg['page_id']}/feed"
    payload: Dict[str, str] = {"message": message[:5000], "access_token": cfg["token"]}
    if link:
        payload["link"] = link

    try:
        res = http_post(url, payload, 15)
        return {"ok": bool(res.get("id")), "platform": "facebook", "post_id": res.get("id", ""), "raw": res}
    except Exception as exc:
        return {"ok": False, "platform": "facebook", "error": redact_meta_secrets(str(exc))}


def publish_instagram_media(
    caption: str,
    image_url: Optional[str] = None,
    video_url: Optional[str] = None,
    http_post: Callable[[str, Dict[str, str], int], Dict[str, Any]] = _default_post_form,
) -> Dict[str, Any]:
    """Publish an Image or Reel to @rakshanet_india via 2-step Instagram Graph API."""
    cfg = get_meta_config()
    if not cfg["ready_ig"]:
        return {
            "ok": False,
            "status": "STANDBY_AWAITING_META_KEYS",
            "missing": [k for k in ("META_PAGE_ACCESS_TOKEN", "IG_BUSINESS_ID") if k in cfg["missing"]],
        }
    if not image_url and not video_url:
        return {"ok": False, "platform": "instagram", "error": "Provide either image_url or video_url"}

    create_url = f"{GRAPH_API_BASE}/{cfg['ig_id']}/media"
    create_payload: Dict[str, str] = {
        "caption": caption[:MAX_IG_CAPTION],
        "access_token": cfg["token"],
    }
    if video_url:
        create_payload["media_type"] = "REELS"
        create_payload["video_url"] = video_url
    else:
        create_payload["image_url"] = image_url or ""

    try:
        step1 = http_post(create_url, create_payload, 20)
        creation_id = str(step1.get("id") or "")
        if not creation_id:
            return {"ok": False, "platform": "instagram", "error": "Container creation failed"}

        pub_url = f"{GRAPH_API_BASE}/{cfg['ig_id']}/media_publish"
        step2 = http_post(pub_url, {"creation_id": creation_id, "access_token": cfg["token"]}, 20)
        return {
            "ok": bool(step2.get("id")),
            "platform": "instagram",
            "creation_id": creation_id,
            "media_id": step2.get("id", ""),
        }
    except Exception as exc:
        return {"ok": False, "platform": "instagram", "error": redact_meta_secrets(str(exc))}


def _run_self_tests() -> None:
    keys = ("META_PAGE_ACCESS_TOKEN", "META_PAGE_ID", "IG_BUSINESS_ID")
    saved = {k: os.environ.get(k) for k in keys}
    try:
        # Test 1: Missing keys -> graceful STANDBY_AWAITING_META_KEYS
        for k in keys:
            os.environ.pop(k, None)
        r_fb_wait = publish_facebook_post("Test alert")
        r_ig_wait = publish_instagram_media("Test caption", image_url="https://example.com/a.jpg")
        assert r_fb_wait["status"] == "STANDBY_AWAITING_META_KEYS", r_fb_wait
        assert r_ig_wait["status"] == "STANDBY_AWAITING_META_KEYS", r_ig_wait

        # Set mock env vars for Tests 2 & 3
        os.environ["META_PAGE_ACCESS_TOKEN"] = "DUMMY_TEST_META_TOK_123"
        os.environ["META_PAGE_ID"] = "100200300"
        os.environ["IG_BUSINESS_ID"] = "900800700"

        calls: List[str] = []

        def mock_post(url: str, data: Dict[str, str], timeout: int) -> Dict[str, Any]:
            calls.append(url)
            if url.endswith("/feed"):
                return {"id": "fb_post_999"}
            if url.endswith("/media"):
                return {"id": "ig_container_111"}
            if url.endswith("/media_publish"):
                return {"id": "ig_live_222"}
            return {}

        # Test 2: Facebook Page post
        r_fb = publish_facebook_post("Digital Arrest Alert!", link="https://devanshshukla938.github.io/RakshaNet/", http_post=mock_post)
        assert r_fb["ok"] is True and r_fb["post_id"] == "fb_post_999", r_fb

        # Test 3: Instagram 2-step Reel publish
        r_ig = publish_instagram_media("Stay safe from UPI scams!", video_url="https://example.com/reel.mp4", http_post=mock_post)
        assert r_ig["ok"] is True and r_ig["media_id"] == "ig_live_222", r_ig
        assert any(u.endswith("/media") for u in calls) and any(u.endswith("/media_publish") for u in calls)

        # Test 4: Caption formatter
        cap = build_meta_caption("Fake CBI Digital Arrest Alert", "SCAM", "Police never arrest on video calls.")
        assert len(cap) <= MAX_IG_CAPTION and "1930" in cap and "Devansh Shukla" in cap and "IST" in cap, cap

        # Test 5: Token redaction
        leaked = "HTTP 400 on https://graph.facebook.com/v21.0/me?access_token=SUPERSECRET999&fields=id"
        cleaned = redact_meta_secrets(leaked)
        assert "SUPERSECRET999" not in cleaned and "[REDACTED_META_TOKEN]" in cleaned, cleaned
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    print("META_SYNC_SELF_TESTS_5_OF_5_PASSED")


if __name__ == "__main__":
    _run_self_tests()
