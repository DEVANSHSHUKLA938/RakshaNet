"""
RakshaNet India 3.0 — Self-Healing Watchdog & Admin Telegram Alert Engine
Architect: Devansh Shukla
Budget: Rs. 0 (100% Python Stdlib — Zero External Dependencies)
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

IST_TZ = timezone(timedelta(hours=5, minutes=30))

DEFAULT_ENDPOINTS: Dict[str, str] = {
    "render_origin": "https://rakshanet-8ldu.onrender.com/health",
    "cloudflare_edge": "https://rakshanet-edge.devanshshukla938.workers.dev/health",
    "website_hub": "https://devanshshukla938.github.io/RakshaNet/",
    "video_tracker": "https://rakshanet-8ldu.onrender.com/api/video-tracker",
}

_REDACT_RE = re.compile(
    r"(gsk_[A-Za-z0-9]{10,}|AIza[0-9A-Za-z_-]{20,}|eyJhbGciOi[A-Za-z0-9._-]{15,}|\d{8,12}:[A-Za-z0-9_-]{25,})"
)


def now_ist_str() -> str:
    return datetime.now(IST_TZ).strftime("%d %b %Y, %I:%M %p IST")


def redact_secrets(text: Any) -> str:
    return _REDACT_RE.sub("[REDACTED_SECRET]", str(text or ""))


class AlertCooldownGuard:
    """Prevents Telegram alert flooding for repeated identical failures."""

    def __init__(self, cooldown_seconds: int = 1800) -> None:
        self.cooldown_seconds = cooldown_seconds
        self._last_sent: Dict[str, float] = {}

    def should_send(self, key: str, now: Optional[float] = None) -> bool:
        ts = time.monotonic() if now is None else float(now)
        prev = self._last_sent.get(key)
        if prev is not None and (ts - prev) < self.cooldown_seconds:
            return False
        self._last_sent[key] = ts
        return True


ALERT_COOLDOWN = AlertCooldownGuard(cooldown_seconds=1800)


def _http_get_probe(url: str, timeout: int = 15) -> Tuple[int, Dict[str, str], str]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "RakshaNet-Watchdog/3.0"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        status = int(getattr(resp, "status", 200))
        hdrs = {k.lower(): v for k, v in resp.headers.items()}
        body = resp.read(8192).decode("utf-8", errors="ignore")
        return status, hdrs, body


def _http_post_telegram(url: str, payload: Dict[str, Any], timeout: int = 12) -> Dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "User-Agent": "RakshaNet-Watchdog/3.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore") or "{}")


def probe_endpoint(
    name: str,
    url: str,
    http_get: Callable[[str, int], Tuple[int, Dict[str, str], str]] = _http_get_probe,
) -> Dict[str, Any]:
    t0 = time.monotonic()
    try:
        status, hdrs, body = http_get(url, 15)
        latency_ms = int((time.monotonic() - t0) * 1000)
        ok = 200 <= status < 300
        detail = f"HTTP {status}"

        if ok and name == "video_tracker":
            parsed = json.loads(body or "{}")
            if not isinstance(parsed, dict) or "items" not in parsed:
                ok = False
                detail = "invalid_tracker_json"
            else:
                detail = f"HTTP 200 ({len(parsed.get('items') or [])} items)"
        elif ok and name == "cloudflare_edge":
            waf = hdrs.get("x-rakshanet-edge", "missing")
            detail = f"HTTP 200 (Edge: {waf})"

        return {
            "name": name,
            "url": url,
            "ok": ok,
            "status": status,
            "latency_ms": latency_ms,
            "detail": detail,
        }
    except urllib.error.HTTPError as exc:
        return {
            "name": name,
            "url": url,
            "ok": False,
            "status": exc.code,
            "latency_ms": int((time.monotonic() - t0) * 1000),
            "detail": redact_secrets(f"HTTP {exc.code}: {exc.reason}"),
        }
    except Exception as exc:
        return {
            "name": name,
            "url": url,
            "ok": False,
            "status": 0,
            "latency_ms": int((time.monotonic() - t0) * 1000),
            "detail": redact_secrets(f"{type(exc).__name__}: {exc}"),
        }


def run_full_health_check(
    endpoints: Optional[Dict[str, str]] = None,
    http_get: Callable[[str, int], Tuple[int, Dict[str, str], str]] = _http_get_probe,
) -> Dict[str, Any]:
    targets = endpoints or DEFAULT_ENDPOINTS
    results = [probe_endpoint(name, url, http_get=http_get) for name, url in targets.items()]
    failed = [r["name"] for r in results if not r["ok"]]
    return {
        "checked_at_ist": now_ist_str(),
        "overall_ok": len(failed) == 0,
        "failed_components": failed,
        "checks": results,
    }


def send_admin_alert(
    component: str,
    error_detail: str,
    cooldown: AlertCooldownGuard = ALERT_COOLDOWN,
    http_post: Callable[..., Dict[str, Any]] = _http_post_telegram,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """Send a redacted, cooldown-protected alert to Devansh's private Telegram ADMIN_ID."""
    safe_comp = re.sub(r"[^a-zA-Z0-9_.-]", "_", str(component or "unknown"))[:50]
    safe_err = redact_secrets(error_detail)[:600]
    dedup_key = f"{safe_comp}:{safe_err[:80]}"

    if not cooldown.should_send(dedup_key, now=now):
        return {"sent": False, "reason": "cooldown_active"}

    bot_token = os.environ.get("BOT_TOKEN", "").strip()
    admin_id = os.environ.get("ADMIN_ID", "").strip()
    if not bot_token or not admin_id:
        return {"sent": False, "reason": "missing_telegram_credentials"}

    msg = (
        f"🚨 RakshaNet Watchdog Alert\n"
        f"Time: {now_ist_str()}\n"
        f"Component: {safe_comp}\n"
        f"Error: {safe_err}\n"
        f"Action: Auto-fallback active; check Render/GitHub logs if error persists."
    )
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    try:
        resp = http_post(url, {"chat_id": admin_id, "text": msg}, 12)
        return {"sent": bool(resp.get("ok")), "reason": "ok" if resp.get("ok") else "telegram_rejected"}
    except Exception as exc:
        return {"sent": False, "reason": redact_secrets(f"{type(exc).__name__}: {exc}")}


def _run_self_tests() -> None:
    # Test 1: All 4 endpoints healthy
    def mock_ok(url: str, timeout: int) -> Tuple[int, Dict[str, str], str]:
        if "video-tracker" in url:
            return 200, {}, '{"items":[{"id":1}]}'
        return 200, {"x-rakshanet-edge": "WAF-v3"}, "OK"

    rep1 = run_full_health_check(http_get=mock_ok)
    assert rep1["overall_ok"] is True and rep1["failed_components"] == [], rep1

    # Test 2: Render returns 503 -> flagged cleanly
    def mock_render_down(url: str, timeout: int) -> Tuple[int, Dict[str, str], str]:
        if url.endswith("/health") and "onrender" in url:
            raise urllib.error.HTTPError(url, 503, "Service Unavailable", {}, None)
        return mock_ok(url, timeout)

    rep2 = run_full_health_check(http_get=mock_render_down)
    assert rep2["overall_ok"] is False and rep2["failed_components"] == ["render_origin"], rep2

    # Test 3: Cooldown blocks duplicate alert within 30 min, allows after 30 min
    saved_tok, saved_adm = os.environ.get("BOT_TOKEN"), os.environ.get("ADMIN_ID")
    try:
        os.environ["BOT_TOKEN"] = "12345678:AABBCCDDEEFFGGHHIIJJKKLLMMNNOOPP"
        os.environ["ADMIN_ID"] = "99999999"
        sent_payloads: List[Dict[str, Any]] = []

        def mock_tg(url: str, payload: Dict[str, Any], timeout: int) -> Dict[str, Any]:
            sent_payloads.append(payload)
            return {"ok": True}

        cd = AlertCooldownGuard(cooldown_seconds=1800)
        a1 = send_admin_alert("render_origin", "Failed with gsk_secretkey1234567890", cooldown=cd, http_post=mock_tg, now=100.0)
        a2 = send_admin_alert("render_origin", "Failed with gsk_secretkey1234567890", cooldown=cd, http_post=mock_tg, now=200.0)
        a3 = send_admin_alert("render_origin", "Failed with gsk_secretkey1234567890", cooldown=cd, http_post=mock_tg, now=2000.0)
        assert a1["sent"] is True and a2["sent"] is False and a2["reason"] == "cooldown_active" and a3["sent"] is True

        # Test 4: Secret redaction verified in Telegram message text
        assert "gsk_secretkey" not in sent_payloads[0]["text"]
        assert "[REDACTED_SECRET]" in sent_payloads[0]["text"]
    finally:
        if saved_tok is None:
            os.environ.pop("BOT_TOKEN", None)
        else:
            os.environ["BOT_TOKEN"] = saved_tok
        if saved_adm is None:
            os.environ.pop("ADMIN_ID", None)
        else:
            os.environ["ADMIN_ID"] = saved_adm

    # Test 5: IST timestamp string format
    assert now_ist_str().endswith("IST")

    print("HEALTH_MONITOR_SELF_TESTS_5_OF_5_PASSED")


if __name__ == "__main__":
    if "--live" in sys.argv:
        report = run_full_health_check()
        print(json.dumps(report, indent=2))
        if not report["overall_ok"]:
            for chk in report["checks"]:
                if not chk["ok"]:
                    send_admin_alert(chk["name"], chk["detail"])
    else:
        _run_self_tests()
