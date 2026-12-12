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
