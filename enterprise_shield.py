import hashlib
import hmac
import json
import os
import sqlite3
import time
import urllib.request

DB_FILE = os.getenv("DB_FILE", "rakshanet.db")


def sign_webhook_payload(payload: dict, secret: str = "") -> tuple:
    sec = (secret or os.getenv("WEBHOOK_SECRET", "rakshanet-hmac-default")).encode("utf-8")
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    sig = hmac.new(sec, body, hashlib.sha256).hexdigest()
    return body, f"sha256={sig}"


def verify_webhook_signature(body: bytes, signature_header: str, secret: str = "") -> bool:
    sec = (secret or os.getenv("WEBHOOK_SECRET", "rakshanet-hmac-default")).encode("utf-8")
    expected = "sha256=" + hmac.new(sec, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, (signature_header or "").strip())


def log_audit_event(tenant_id: str, action: str, target: str, status: str = "OK"):
    now = int(time.time())
    try:
        conn = sqlite3.connect(DB_FILE)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS audit_logs "
            "(id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id TEXT, action TEXT, target TEXT, status TEXT, ts INT)"
        )
        conn.execute(
            "INSERT INTO audit_logs (tenant_id, action, target, status, ts) VALUES (?, ?, ?, ?, ?)",
            ((tenant_id or "public")[:64], action[:64], target[:240], status[:32], now),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass
    su = os.getenv("SUPABASE_URL", "").strip().split("/rest/")[0].rstrip("/")
    sk = os.getenv("SUPABASE_KEY", "").strip()
    if su and sk:
        try:
            req = urllib.request.Request(
                f"{su}/rest/v1/audit_logs",
                data=json.dumps({"tenant_id": tenant_id or "public", "action": action, "target": target[:200], "status": status, "ts": now}).encode("utf-8"),
                headers={"apikey": sk, "Authorization": f"Bearer {sk}", "Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=4)
        except Exception:
            pass

import re
import socket
import urllib.parse
from datetime import datetime, timezone


def scan_brand_impersonation(brand_name: str, official_domain: str = "") -> dict:
    b = re.sub(r"[^a-z0-9]", "", (brand_name or "").lower())
    off = (official_domain or "").strip().lower().replace("https://", "").replace("http://", "").split("/")[0]
    if len(b) < 2:
        return {"error": "Brand name too short"}

    live_lookalikes = []
    # 1) Active DNS check on common Indian coaching/brand scam permutations
    perms = [
        f"{b}-official.com", f"{b}-fees.com", f"{b}-admission.com",
        f"{b}-scholarship.xyz", f"{b}-pay.in", f"{b}support.xyz",
    ]
    from concurrent.futures import ThreadPoolExecutor as _TPE
    def _resolve_perm(_d):
        try:
            _ip = socket.gethostbyname(_d)
            return {"domain": _d, "ip": _ip, "source": "Active DNS Permutation"} if _ip else None
        except Exception:
            return None
    _targets = [d for d in perms if not (off and (d == off or d.endswith("." + off)))]
    with _TPE(max_workers=6) as _pool:
        for _hit in _pool.map(_resolve_perm, _targets):
            if _hit:
                live_lookalikes.append(_hit)

    # 2) crt.sh SSL certificate lookalike check
    try:
        u = f"https://crt.sh/?q=%25{urllib.parse.quote(b)}-%25&output=json"
        req = urllib.request.Request(u, headers={"User-Agent": "RakshaNet-BrandShield/1.0"})
        with urllib.request.urlopen(req, timeout=7) as r:
            raw = r.read(800000).decode("utf-8", "ignore")
        rows = json.loads(raw) if raw.strip().startswith("[") else []
        seen = {x["domain"] for x in live_lookalikes}
        for row in rows[:30]:
            for dom in (row.get("name_value") or "").lower().splitlines():
                dom = dom.strip().lstrip("*.")
                if not dom or "." not in dom or dom in seen:
                    continue
                if off and (dom == off or dom.endswith("." + off)):
                    continue
                seen.add(dom)
                live_lookalikes.append({"domain": dom, "ip": "CT-Log", "source": "crt.sh SSL"})
                if len(live_lookalikes) >= 10:
                    break
            if len(live_lookalikes) >= 10:
                break
    except Exception:
        pass

    log_audit_event("b2b", "BRAND_SCAN", f"{brand_name} ({off})", f"FOUND:{len(live_lookalikes)}")
    return {
        "brand": brand_name,
        "official_domain": off or "Not specified",
        "suspicious_count": len(live_lookalikes),
        "findings": live_lookalikes,
        "advisory": "Report impersonators via /takedown <domain> and cybercrime.gov.in (1930).",
    }


def generate_monthly_telemetry_report() -> dict:
    now_dt = datetime.now(timezone.utc)
    month_label = now_dt.strftime("%B %Y")
    counts = {"narratives": 0, "url_cache": 0, "ct_alerts": 0, "evidence_vault": 0, "audit_logs": 0, "video_hashes": 0}
    try:
        conn = sqlite3.connect(DB_FILE)
        for tbl in counts:
            try:
                row = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()
                counts[tbl] = int(row[0]) if row else 0
            except Exception:
                pass
        conn.close()
    except Exception:
        pass

    report_md = (
        f"=== RAKSHANET INDIA — MONTHLY CYBER-FRAUD TELEMETRY REPORT ({month_label}) ===\n"
        f"Author & Lead Architect: Devansh Shukla\n"
        f"Portal: https://devanshshukla938.github.io/RakshaNet/ | Citizen Helpline: 1930\n\n"
        f"1. TELEMETRY SUMMARY (LIVE DB)\n"
        f"• Verified Narrative Debunks : {counts['narratives']}\n"
        f"• Scanned/Cached URLs & APKs : {counts['url_cache']}\n"
        f"• Pre-Attack CT SSL Alerts   : {counts['ct_alerts']}\n"
        f"• SHA-256 Evidence Records   : {counts['evidence_vault']}\n"
        f"• Debunked Video Fingerprints: {counts['video_hashes']}\n"
        f"• Security Audit Events      : {counts['audit_logs']}\n\n"
        f"2. TOP INDIA THREAT VECTORS TRACKED\n"
        f"• Fake Bank/KYC & RTO-Challan Trojan APKs (SMS/Accessibility Stealers)\n"
        f"• 'Digital Arrest' Video-Call Extortion Scams\n"
        f"• Pre-Attack Lookalike SSL Domains targeting BFSI & Govt Portals\n"
        f"• Recycled Gaming/Conflict Clips & Economic/UPI FUD Narratives\n\n"
        f"3. CITIZEN ACTION\n"
        f"Verify before sharing via @rakshanet_devansh_bot | Report cyber fraud at cybercrime.gov.in or dial 1930."
    )
    return {"month": month_label, "counts": counts, "report_text": report_md}
