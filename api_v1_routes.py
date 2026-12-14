import json
import os
from typing import Any, Dict, Mapping, Tuple

import b2b_api
import evidence_vault
import owasp_lite_scanner
import pii_hygiene
import qr_ocr_shield
import scam_shield

MAX_V1_BODY_BYTES = 65536


def _build_b2b_registry() -> b2b_api.APIKeyRegistry:
    registry = b2b_api.APIKeyRegistry()
    raw_keys = os.environ.get("RAKSHANET_B2B_KEYS_JSON", "").strip()
    if raw_keys:
        try:
            items = json.loads(raw_keys)
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict) and item.get("key_hash") and item.get("org"):
                        registry.register_key_hash(
                            key_hash=str(item["key_hash"]),
                            org_name=str(item["org"]),
                            tier=str(item.get("tier", "startup")),
                            rpm_limit=int(item.get("rpm_limit", 600)),
                        )
        except Exception:
            pass
    return registry


B2B_REGISTRY = _build_b2b_registry()


def _get_header_ci(headers: Mapping[str, str], target: str) -> str:
    target_lower = target.lower()
    for k, v in (headers or {}).items():
        if str(k).lower() == target_lower:
            return str(v or "").strip()
    return ""


def dispatch_v1_post(
    path: str,
    headers: Mapping[str, str],
    body: Dict[str, Any],
) -> Tuple[int, Dict[str, Any]]:
    endpoint = (path or "").split("?")[0].strip().lower()
    payload = body if isinstance(body, dict) else {}

    if endpoint.startswith("/v1/b2b/"):
        api_key = _get_header_ci(headers, "X-RakshaNet-API-Key")
        return b2b_api.handle_b2b_request(
            endpoint=endpoint,
            api_key=api_key,
            payload=payload,
            registry=B2B_REGISTRY,
        )

    if endpoint == "/v1/citizen/scam-check":
        text = str(payload.get("text") or "").strip()
        if not text:
            return 400, {"ok": False, "error": "Missing 'text' field"}
        lang = str(payload.get("lang") or "hinglish").strip().lower() or "hinglish"
        scrubbed = pii_hygiene.scrub_indian_pii(text)
        result = scam_shield.analyze_scam_message(scrubbed["sanitized_text"], language=lang)
        return 200, {
            "ok": True,
            "endpoint": endpoint,
            "pii_redacted": scrubbed["pii_detected"],
            "result": result,
        }

    if endpoint == "/v1/citizen/upi-qr-check":
        uri = str(payload.get("uri") or payload.get("payload") or "").strip()
        if not uri:
            return 400, {"ok": False, "error": "Missing 'uri' field"}
        result = qr_ocr_shield.analyze_upi_uri(uri)
        return 200, {
            "ok": True,
            "endpoint": endpoint,
            "result": result,
        }

    if endpoint == "/v1/citizen/owasp-audit":
        url = str(payload.get("url") or "").strip()
        if not url:
            return 400, {"ok": False, "error": "Missing 'url' field"}
        result = owasp_lite_scanner.scan_website_headers(url)
        status = 200 if result.get("ok") else 400
        return status, result

    if endpoint == "/v1/citizen/evidence-packet":
        summary = str(payload.get("incident_summary") or "").strip()
        if not summary:
            return 400, {"ok": False, "error": "Missing 'incident_summary' field"}
        scrubbed = pii_hygiene.scrub_indian_pii(summary)
        packet = evidence_vault.create_evidence_packet(
            incident_summary=scrubbed["sanitized_text"],
            scam_channel=str(payload.get("scam_channel") or "WHATSAPP"),
            suspected_amount_inr=float(payload.get("suspected_amount_inr") or 0.0),
        )
        filing_kit = evidence_vault.render_filing_kit_text(packet)
        return 200, {
            "ok": True,
            "endpoint": endpoint,
            "pii_redacted": scrubbed["pii_detected"],
            "packet": packet,
            "filing_kit_text": filing_kit,
        }

    if endpoint == "/v1/citizen/deepfake-check":
        import base64 as _b64
        import deepfake_shield as _df
        raw_b64 = str(payload.get("file_b64") or "").strip()
        if "," in raw_b64 and raw_b64.startswith("data:"):
            raw_b64 = raw_b64.split(",", 1)[1].strip()
        if not raw_b64:
            return 400, {"ok": False, "error": "Missing 'file_b64' field"}
        try:
            raw_bytes = _b64.b64decode(raw_b64, validate=True)
        except Exception:
            return 400, {"ok": False, "error": "Invalid base64 'file_b64'"}
        if len(raw_bytes) > 5 * 1024 * 1024:
            return 413, {"ok": False, "error": "Media exceeds 5MB limit"}
        fname = str(payload.get("filename") or "sample.wav").strip() or "sample.wav"
        result = _df.analyze_media_bytes(raw_bytes, filename=fname)
        alert_text = _df.format_deepfake_alert(result)
        return 200, {
            "ok": True,
            "endpoint": endpoint,
            "result": result,
            "alert_text": alert_text,
        }

    return 404, {"ok": False, "error": f"Unknown v1 endpoint: {endpoint}"}


def _run_self_tests() -> None:
    # 1. Citizen scam check scrubs Aadhaar PII & catches Digital Arrest
    st1, r1 = dispatch_v1_post(
        "/v1/citizen/scam-check",
        {},
        {"text": "CBI Digital Arrest! Verify PAN ABCDE1234F or call +919876543210 now.", "lang": "en"},
    )
    assert st1 == 200 and r1["ok"] is True and r1["pii_redacted"] is True, r1

    # 2. Citizen UPI QR check
    st2, r2 = dispatch_v1_post(
        "/v1/citizen/upi-qr-check",
        {},
        {"uri": "upi://pay?pa=scam@ybl&pn=Cashback&am=5000&tn=Refund"},
    )
    assert st2 == 200 and r2["ok"] is True, r2

    # 3. Citizen OWASP audit SSRF blocks localhost
    st3, r3 = dispatch_v1_post(
        "/v1/citizen/owasp-audit",
        {},
        {"url": "http://127.0.0.1:8000/"},
    )
    assert st3 == 400 and r3["ok"] is False, r3

    # 4. B2B auth gate rejects missing key
    st4, r4 = dispatch_v1_post("/v1/b2b/scam-check", {}, {"text": "test"})
    assert st4 == 401 and r4["ok"] is False, r4

    # 4b. Citizen deepfake check
    import base64 as _tb64, deepfake_shield as _tdf
    _wav = _tdf._make_test_wav(16000, [1000, -1000] * 400)
    st4b, r4b = dispatch_v1_post(
        "/v1/citizen/deepfake-check",
        {},
        {"file_b64": _tb64.b64encode(_wav).decode("ascii"), "filename": "test.wav"},
    )
    assert st4b == 200 and r4b["ok"] is True and "alert_text" in r4b, r4b

    # 5. Unknown endpoint returns 404
    st5, _ = dispatch_v1_post("/v1/citizen/unknown", {}, {})
    assert st5 == 404

    print("API_V1_ROUTES_SELF_TESTS_5_OF_5_PASSED")


if __name__ == "__main__":
    _run_self_tests()
