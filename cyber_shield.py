import ipaddress as _rn_ip
import socket as _rn_sock
import urllib.parse as _rn_up


def is_safe_public_host(host_or_url: str) -> bool:
    raw = (host_or_url or "").strip().lower()
    if not raw:
        return False
    if "://" in raw:
        host = (_rn_up.urlparse(raw).hostname or "").strip().lower()
    else:
        host = raw.split("/")[0].split(":")[0].strip().lower()
    if not host or host in ("localhost", "localhost.localdomain") or host.endswith((".local", ".internal")):
        return False
    try:
        ip_lit = _rn_ip.ip_address(host)
        return not (ip_lit.is_private or ip_lit.is_loopback or ip_lit.is_link_local or ip_lit.is_multicast or ip_lit.is_reserved)
    except ValueError:
        pass
    try:
        ip = _rn_ip.ip_address(_rn_sock.gethostbyname(host))
        return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved)
    except Exception:
        return True  # Non-resolving public-looking domain still needs phishing heuristic scan


import difflib
import hashlib
import json
import os
import re
import sqlite3
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone

try:
    from rapidfuzz import fuzz as _rf_fuzz
except Exception:
    _rf_fuzz = None

DB_FILE = os.getenv("DB_FILE", "rakshanet.db")
CACHE_TTL = 21600  # 6 hours

_FEED_CACHE = {"ts": 0.0, "urls": set(), "domains": set()}

OFFICIAL_DOMAINS = {
    "gov.in", "nic.in", "sbi.co.in", "onlinesbi.sbi", "hdfcbank.com",
    "icicibank.com", "axisbank.com", "kotak.com", "pnbindia.in",
    "bankofbaroda.in", "npci.org.in", "uidai.gov.in", "epfindia.gov.in",
    "incometax.gov.in", "parivahan.gov.in", "indiapost.gov.in",
    "irctc.co.in", "paytm.com", "phonepe.com", "razorpay.com",
    "cybercrime.gov.in", "cert-in.org.in",
}

INDIAN_BRANDS = [
    "sbi", "onlinesbi", "hdfcbank", "icicibank", "axisbank", "kotak",
    "pnbindia", "bankofbaroda", "uidai", "aadhaar", "epfindia",
    "incometax", "parivahan", "echallan", "indiapost", "npci",
    "bhimupi", "paytm", "phonepe", "razorpay", "irctc", "pmkisan",
    "cybercrime",
]

SUSPICIOUS_TLDS = (".xyz", ".top", ".click", ".vip", ".club", ".online", ".site", ".icu", ".buzz", ".monster", ".shop")
SHORTENERS = ("bit.ly", "tinyurl.com", "t.co", "is.gd", "cutt.ly", "rb.gy", "shorturl.at", "goo.gl")


def _ensure_cache_table():
    try:
        conn = sqlite3.connect(DB_FILE)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS url_cache "
            "(target TEXT PRIMARY KEY, verdict TEXT, risk INT, details TEXT, ts INT)"
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


def _get_cached(target: str):
    _ensure_cache_table()
    try:
        conn = sqlite3.connect(DB_FILE)
        row = conn.execute(
            "SELECT verdict, risk, details, ts FROM url_cache WHERE target=?",
            (target,),
        ).fetchone()
        conn.close()
        if row and (int(time.time()) - int(row[3])) < CACHE_TTL:
            return row[0], int(row[1]), row[2]
    except Exception:
        pass
    return None


def _set_cached(target: str, verdict: str, risk: int, details: str):
    _ensure_cache_table()
    try:
        conn = sqlite3.connect(DB_FILE)
        conn.execute(
            "INSERT OR REPLACE INTO url_cache (target, verdict, risk, details, ts) VALUES (?, ?, ?, ?, ?)",
            (target, verdict, int(risk), details[:800], int(time.time())),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


def _refresh_threat_feeds():
    now = time.time()
    if now - _FEED_CACHE["ts"] < CACHE_TTL and (_FEED_CACHE["urls"] or _FEED_CACHE["domains"]):
        return
    urls, domains = set(), set()
    feed_specs = [
        ("https://openphish.com/feed.txt", "url", 10000),
        ("https://urlhaus.abuse.ch/downloads/text_online/", "url", 10000),
        ("https://raw.githubusercontent.com/mitchellkrogza/Phishing.Database/master/phishing-domains-ACTIVE.txt", "domain", 25000),
    ]
    for f_url, kind, cap in feed_specs:
        try:
            req = urllib.request.Request(f_url, headers={"User-Agent": "RakshaNet-Shield/1.0"})
            with urllib.request.urlopen(req, timeout=6) as resp:
                cnt = 0
                for raw in resp:
                    ln = raw.decode("utf-8", "ignore").strip().lower()
                    if not ln or ln.startswith("#"):
                        continue
                    if kind == "url":
                        urls.add(ln)
                        try:
                            d = urllib.parse.urlparse(ln).netloc.split(":")[0]
                            if d:
                                domains.add(d)
                        except Exception:
                            pass
                    else:
                        domains.add(ln)
                    cnt += 1
                    if cnt >= cap:
                        break
        except Exception:
            pass
    _FEED_CACHE["ts"] = now
    if urls:
        _FEED_CACHE["urls"] = urls
    if domains:
        _FEED_CACHE["domains"] = domains


def _unwrap_url(u: str) -> str:
    try:
        dom = urllib.parse.urlparse(u).netloc.lower().split(":")[0]
        if any(dom == s or dom.endswith("." + s) for s in SHORTENERS):
            req = urllib.request.Request(u, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=4) as r:
                return r.geturl() or u
    except Exception:
        pass
    return u


def _is_official_domain(dom: str) -> bool:
    dom = dom.lower().strip(".")
    return any(dom == o or dom.endswith("." + o) for o in OFFICIAL_DOMAINS)


def _check_typosquatting(dom: str):
    if _is_official_domain(dom):
        return 0, ""
    parts = [p for p in dom.lower().split(".") if p and p not in ("www", "com", "in", "co", "org", "net", "info")]
    best_brand, best_score = "", 0
    for token in parts:
        for b in INDIAN_BRANDS:
            if b in token and token != b:
                return 65, f"Lookalike domain '{dom}' impersonates '{b}'"
            score = int(_rf_fuzz.ratio(token, b)) if _rf_fuzz else int(difflib.SequenceMatcher(None, token, b).ratio() * 100)
            if score > best_score:
                best_score, best_brand = score, b
    if best_score >= 82:
        return 60, f"Typosquatting ({best_score}% match to '{best_brand}')"
    return 0, ""


def _rdap_domain_age_days(dom: str):
    parts = dom.lower().strip(".").split(".")
    reg_dom = ".".join(parts[-3:]) if len(parts) >= 3 and parts[-2] in ("co", "gov", "nic", "org", "ac") else ".".join(parts[-2:])
    try:
        req = urllib.request.Request(f"https://rdap.org/domain/{reg_dom}", headers={"User-Agent": "RakshaNet/1.0"})
        with urllib.request.urlopen(req, timeout=4) as r:
            data = json.loads(r.read().decode("utf-8", "ignore"))
        for ev in data.get("events", []):
            if ev.get("eventAction") == "registration" and ev.get("eventDate"):
                dt_str = ev["eventDate"].replace("Z", "+00:00")
                dt = datetime.fromisoformat(dt_str)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return max(0, (datetime.now(timezone.utc) - dt).days)
    except Exception:
        pass
    return None


def _ai_fallback_url_verdict(url: str, dom: str, clues: list) -> str:
    prompt = (
        f"Classify if this URL/domain is likely PHISHING or SAFE for an Indian citizen.\n"
        f"URL: {url[:220]}\nDomain: {dom}\nClues: {'; '.join(clues) or 'None'}\n"
        f"Reply in 1 short line starting with PHISHING or SAFE followed by a 10-word reason."
    )
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key:
        try:
            body = json.dumps({"model": "llama-3.1-8b-instant", "messages": [{"role": "user", "content": prompt}], "max_tokens": 60}).encode()
            req = urllib.request.Request(
                "https://api.groq.com/openai/v1/chat/completions",
                data=body,
                headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                method="POST",
            )
            res = json.loads(urllib.request.urlopen(req, timeout=6).read().decode())
            return res["choices"][0]["message"]["content"].strip()
        except Exception:
            pass
    gem_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gem_key:
        try:
            body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode()
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={urllib.parse.quote(gem_key)}",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            res = json.loads(urllib.request.urlopen(req, timeout=6).read().decode())
            return res["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception:
            pass
    cf_acc, cf_tok = os.getenv("CF_ACCOUNT_ID", "").strip(), os.getenv("CF_API_TOKEN", "").strip()
    if cf_acc and cf_tok:
        try:
            body = json.dumps({"messages": [{"role": "user", "content": prompt}]}).encode()
            req = urllib.request.Request(
                f"https://api.cloudflare.com/client/v4/accounts/{cf_acc}/ai/run/@cf/meta/llama-3.1-8b-instruct",
                data=body,
                headers={"Authorization": f"Bearer {cf_tok}", "Content-Type": "application/json"},
                method="POST",
            )
            res = json.loads(urllib.request.urlopen(req, timeout=6).read().decode())
            return (res.get("result") or {}).get("response", "").strip()
        except Exception:
            pass
    return ""


def scan_url_3layer(u: str, use_feeds: bool = True, use_rdap: bool = True) -> str:
    if not is_safe_public_host(u):
        return "[CYBER THREAT] Blocked private/internal network target (SSRF protection). Verify only public domains and report at cybercrime.gov.in (1930)."
    if not u or not u.startswith(("http://", "https://")):
        return ""
    cached = _get_cached(u.lower())
    if cached:
        verdict, risk, details = cached
        if risk >= 55:
            return f"[CYBER THREAT] {details} Report fraud at cybercrime.gov.in or call 1930."
        return ""

    final_u = _unwrap_url(u)
    parsed = urllib.parse.urlparse(final_u)
    dom = parsed.netloc.lower().split(":")[0]
    risk = 0
    reasons = []

    if final_u.lower().split("?")[0].endswith((".apk", ".exe", ".bat", ".scr", ".vbs")):
        msg = "Suspicious executable/APK download link detected. Do NOT install unknown APKs; report cyber fraud at cybercrime.gov.in or call 1930."
        _set_cached(u.lower(), "CYBER THREAT", 95, msg)
        return f"[CYBER THREAT] {msg}"

    if use_feeds:
        _refresh_threat_feeds()
        if final_u.lower() in _FEED_CACHE["urls"] or dom in _FEED_CACHE["domains"]:
            risk += 90
            reasons.append(f"Matched live global phishing/malware blocklist ({dom})")

    typo_risk, typo_msg = _check_typosquatting(dom)
    if typo_risk:
        risk += typo_risk
        reasons.append(typo_msg)

    if dom.endswith(SUSPICIOUS_TLDS) and not _is_official_domain(dom):
        risk += 25
        reasons.append(f"High-risk TLD ({dom})")

    if use_rdap and risk < 80 and not _is_official_domain(dom):
        age = _rdap_domain_age_days(dom)
        if age is not None and age < 30:
            risk += 35
            reasons.append(f"Newly registered domain ({age} days old)")

    if 25 <= risk < 65:
        ai_txt = _ai_fallback_url_verdict(final_u, dom, reasons)
        if ai_txt.upper().startswith("PHISHING"):
            risk += 35
            reasons.append(ai_txt[:120])

    if risk >= 55:
        summary = "; ".join(reasons[:3]) or f"High-risk phishing domain ({dom})"
        _set_cached(u.lower(), "CYBER THREAT", risk, summary)
        return f"[CYBER THREAT] {summary}. Verify only on official .gov.in/.nic.in portals and report at cybercrime.gov.in (1930)."

    _set_cached(u.lower(), "SAFE", risk, "No blocklist or lookalike match")
    return ""


def scan_apk_file(file_path: str, original_name: str = ""):
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            sha256.update(chunk)
    digest = sha256.hexdigest()

    cached = _get_cached(f"apk:{digest}")
    if cached:
        verdict, risk, details = cached
        return risk, verdict, details.split(" | "), digest, []

    risk = 15
    flags = []
    c2_urls = []
    danger_perms = {
        "RECEIVE_SMS": (30, "Intercepts incoming OTPs/SMS"),
        "READ_SMS": (25, "Reads stored SMS messages"),
        "SEND_SMS": (20, "Can silently send SMS"),
        "BIND_ACCESSIBILITY_SERVICE": (35, "Full screen-read & remote tap control (Accessibility Trojan)"),
        "SYSTEM_ALERT_WINDOW": (15, "Can draw fake banking/UPI overlay screens"),
        "REQUEST_INSTALL_PACKAGES": (15, "Can silently install secondary malware APKs"),
        "READ_CALL_LOG": (15, "Harvests call history"),
    }

    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            names = set(zf.namelist())
            if "AndroidManifest.xml" not in names:
                return 80, "MALICIOUS / CORRUPT APK", ["Missing AndroidManifest.xml"], digest, []
            blob_parts = []
            for entry in sorted(names):
                if entry == "AndroidManifest.xml" or (entry.startswith("classes") and entry.endswith(".dex")):
                    with zf.open(entry) as ef:
                        raw = ef.read(8 * 1024 * 1024)
                        blob_parts.append(raw.decode("utf-8", "ignore"))
                        blob_parts.append(raw.decode("utf-16le", "ignore"))
            corpus = "\n".join(blob_parts)
    except zipfile.BadZipFile:
        return 85, "FAKE / CORRUPT APK", ["File is not a valid Android APK archive"], digest, []

    for perm, (pts, desc) in danger_perms.items():
        if perm in corpus:
            risk += pts
            flags.append(f"{perm}: {desc}")

    found_urls = re.findall(r"https?://[A-Za-z0-9.\-_:/?=&%]+", corpus)
    for u in found_urls:
        ul = u.lower()
        if any(skip in ul for skip in ("schemas.android.com", "w3.org", "apache.org", "googleapis.com", "android.com")):
            continue
        if "api.telegram.org/bot" in ul:
            risk += 40
            flags.append("Hardcoded Telegram Bot C2 exfiltration channel")
        if u not in c2_urls and len(c2_urls) < 5:
            c2_urls.append(u[:120])

    if original_name and any(k in original_name.lower() for k in ("kyc", "challan", "rto", "kisan", "sbi", "hdfc", "aadhaar", "electricity", "update")):
        risk += 20
        flags.append(f"Govt/Bank lure filename ({original_name})")

    risk = min(100, risk)
    verdict = "HIGH-RISK TROJAN APK" if risk >= 60 else ("SUSPICIOUS APK" if risk >= 35 else "LOW-RISK APK")
    _set_cached(f"apk:{digest}", verdict, risk, " | ".join(flags[:5]) or "No high-risk permissions detected")
    return risk, verdict, flags, digest, c2_urls


CT_WATCH_PATTERNS = [
    ("sbi", "%sbi-kyc%"),
    ("sbi", "%onlinesbi-%"),
    ("hdfc", "%hdfc-kyc%"),
    ("icici", "%icici-kyc%"),
    ("parivahan", "%parivahan-%"),
    ("echallan", "%echallan-%"),
    ("pmkisan", "%pmkisan-%"),
    ("uidai", "%aadhaar-%"),
    ("epfindia", "%epfindia-%"),
    ("incometax", "%incometax-%"),
    ("npci", "%bhim-upi%"),
    ("paytm", "%paytm-kyc%"),
]

LURE_WORDS = ("kyc", "login", "update", "verify", "refund", "challan", "reward", "bonus", "apk", "pay", "support", "helpdesk")


def _ensure_ct_table():
    try:
        conn = sqlite3.connect(DB_FILE)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS ct_alerts "
            "(domain TEXT PRIMARY KEY, brand TEXT, issuer TEXT, risk INT, ts INT)"
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


def scan_crtsh_typosquats(max_brands: int = 4):
    import random
    _ensure_ct_table()
    _ensure_cache_table()
    picks = random.sample(CT_WATCH_PATTERNS, min(max_brands, len(CT_WATCH_PATTERNS)))
    alerts = []
    now = int(time.time())
    conn = sqlite3.connect(DB_FILE)
    for brand, pat in picks:
        try:
            url = f"https://crt.sh/?q={urllib.parse.quote(pat)}&output=json"
            req = urllib.request.Request(url, headers={"User-Agent": "RakshaNet-CT-Radar/1.0"})
            with urllib.request.urlopen(req, timeout=8) as r:
                raw = r.read(1500000).decode("utf-8", "ignore")
            rows = json.loads(raw) if raw.strip().startswith("[") else []
        except Exception:
            continue
        seen_batch = set()
        for row in rows[:60]:
            nv = (row.get("name_value") or "").lower()
            issuer = (row.get("issuer_name") or "")[:120]
            for dom in nv.splitlines():
                dom = dom.strip().lstrip("*.")
                if not dom or " " in dom or "." not in dom or dom in seen_batch:
                    continue
                seen_batch.add(dom)
                if _is_official_domain(dom):
                    continue
                risk = 40
                reasons = [f"New SSL cert matching '{brand}'"]
                if any(w in dom for w in LURE_WORDS):
                    risk += 30
                    reasons.append("Contains phishing lure keyword")
                if dom.endswith(SUSPICIOUS_TLDS):
                    risk += 25
                    reasons.append("High-risk TLD")
                t_risk, t_msg = _check_typosquatting(dom)
                if t_risk:
                    risk = max(risk + 15, t_risk + 15)
                    reasons.append(t_msg)
                risk = min(100, risk)
                if risk < 65:
                    continue
                already = conn.execute("SELECT 1 FROM ct_alerts WHERE domain=?", (dom,)).fetchone()
                if already:
                    continue
                conn.execute(
                    "INSERT OR IGNORE INTO ct_alerts (domain, brand, issuer, risk, ts) VALUES (?, ?, ?, ?, ?)",
                    (dom, brand, issuer, risk, now),
                )
                msg = "; ".join(reasons[:3])
                conn.execute(
                    "INSERT OR REPLACE INTO url_cache (target, verdict, risk, details, ts) VALUES (?, ?, ?, ?, ?)",
                    (f"https://{dom}", "CYBER THREAT", risk, msg, now),
                )
                alerts.append({"domain": dom, "brand": brand, "risk": risk, "reason": msg})
    conn.commit()
    conn.close()
    return alerts


def sync_blocklist_entry(target: str, reason: str, kind: str = "URL"):
    su = os.getenv("SUPABASE_URL", "").strip().split("/rest/")[0].rstrip("/")
    sk = os.getenv("SUPABASE_KEY", "").strip()
    if not (su and sk and target):
        return False
    try:
        payload = json.dumps({
            "verdict": "CYBER THREAT",
            "summary": f"[BLOCKLIST:{kind}] {target[:90]} — {reason[:110]}"[:220],
            "proof_url": "https://cybercrime.gov.in",
            "ts": int(time.time()),
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{su}/rest/v1/ledger",
            data=payload,
            headers={"apikey": sk, "Authorization": f"Bearer {sk}", "Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=6)
        return True
    except Exception:
        return False


def risk_gate(score: int) -> str:
    s = max(0, min(100, int(score)))
    if s >= 70:
        return "HIGH RISK"
    if s >= 40:
        return "CAUTION / UNVERIFIED"
    return "LOW RISK"


def _ensure_evidence_table():
    try:
        conn = sqlite3.connect(DB_FILE)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS evidence_vault "
            "(evidence_id TEXT PRIMARY KEY, target TEXT, kind TEXT, risk INT, tier TEXT, indicators TEXT, sha256 TEXT, ts INT)"
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


def record_evidence(target: str, kind: str, risk: int, indicators: list) -> dict:
    _ensure_evidence_table()
    now = int(time.time())
    tier = risk_gate(risk)
    ind_str = " | ".join(indicators[:6]) if indicators else "Technical anomaly"
    raw = f"{target}|{kind}|{risk}|{ind_str}|{now}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    ev_id = digest[:12].upper()
    try:
        conn = sqlite3.connect(DB_FILE)
        conn.execute(
            "INSERT OR REPLACE INTO evidence_vault (evidence_id, target, kind, risk, tier, indicators, sha256, ts) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (ev_id, target[:300], kind[:20], int(risk), tier, ind_str[:600], digest, now),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass
    return {"evidence_id": ev_id, "sha256": digest, "tier": tier, "ts": now, "indicators": ind_str}


def build_takedown_packet(target: str, kind: str = "URL", risk: int = 85, indicators: list = None) -> dict:
    inds = indicators or []
    ev = record_evidence(target, kind, risk, inds)
    ist_dt = datetime.fromtimestamp(ev["ts"], timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    packet_text = (
        f"=== RAKSHANET INDIA — CYBER INCIDENT & TAKEDOWN PACKET ===\n"
        f"Evidence ID : RN-{ev['evidence_id']}\n"
        f"SHA-256     : {ev['sha256']}\n"
        f"Timestamp   : {ist_dt}\n"
        f"Target      : {target}\n"
        f"Risk Score  : {risk}/100 ({ev['tier']})\n"
        f"Indicators  : {ev['indicators']}\n\n"
        f"--- 1) I4C / NATIONAL CYBER CRIME PORTAL (1930) ---\n"
        f"Portal: https://cybercrime.gov.in | Helpline: 1930\n"
        f"Summary: Suspected impersonation/phishing or malicious asset '{target}' flagged with technical indicators ({ev['indicators']}). Requesting urgent blocking & citizen protection.\n\n"
        f"--- 2) CERT-In INCIDENT REPORT ---\n"
        f"Email: incident@cert-in.org.in | Web: https://www.cert-in.org.in\n"
        f"Subject: [Phishing/Malware Indicator] {target[:80]} (Evidence RN-{ev['evidence_id']})\n\n"
        f"--- 3) IT RULES 2021 INTERMEDIARY / REGISTRAR ABUSE NOTICE ---\n"
        f"Notice under Information Technology (Intermediary Guidelines and Digital Media Ethics Code) Rules, 2021 (Rule 3(1)(b)): "
        f"Target '{target}' exhibits high-risk indicators ({ev['indicators']}). Evidence SHA-256: {ev['sha256']}. Requesting expedited review & takedown.\n"
        f"Note: Automated technical risk assessment by RakshaNet India (Devansh Shukla)."
    )
    return {
        "evidence_id": f"RN-{ev['evidence_id']}",
        "sha256": ev["sha256"],
        "risk": int(risk),
        "tier": ev["tier"],
        "target": target,
        "packet": packet_text,
        "portals": {
            "i4c": "https://cybercrime.gov.in",
            "helpline": "1930",
            "cert_in": "https://www.cert-in.org.in",
        },
    }


NCIIPC_SECTORS = {
    "Power & Energy": ("power", "grid", "scada", "energy", "electricity", "ntpc", "solar", "discom", "substation"),
    "BFSI (Banking & UPI)": ("bank", "upi", "npci", "rbi", "swift", "atm", "payment", "sbi", "hdfc", "icici", "razorpay", "finacle"),
    "Telecom & Digital Infra": ("telecom", "5g", "router", "cisco", "fortinet", "vpn", "dns", "bgp", "jio", "airtel", "bsnl", "android", "ios", "chrome", "windows"),
    "Transport & Aviation": ("railway", "irctc", "aviation", "airport", "metro", "parivahan", "fastag", "vahan"),
    "Government & Defence": ("gov.in", "nic.in", "ministry", "defence", "aadhaar", "uidai", "digilocker", "epfindia", "incometax"),
    "Strategic (Space/Health)": ("isro", "drdo", "aiims", "hospital", "health", "atomic", "nuclear"),
}


def tag_nciipc_sector(text: str) -> list:
    tl = (text or "").lower()
    tags = [sec for sec, kws in NCIIPC_SECTORS.items() if any(k in tl for k in kws)]
    return tags or ["General Citizen & Enterprise Tech"]


def fetch_certin_advisories(limit: int = 8) -> list:
    import xml.etree.ElementTree as ET
    advisories = []
    seen = set()

    # Source A: Direct CERT-In homepage / advisories snippet (best-effort)
    try:
        req = urllib.request.Request(
            "https://www.cert-in.org.in/",
            headers={"User-Agent": "Mozilla/5.0 (compatible; RakshaNet-India/1.0)"},
        )
        with urllib.request.urlopen(req, timeout=7) as r:
            html = r.read(400000).decode("utf-8", "ignore")
        for href, title in re.findall(r"""<a[^>]+href=["']([^"']*(?:CIVN|CIAD|advis|Advisory)[^"']*)["'][^>]*>(.*?)</a>""", html, re.I | re.S):
            clean_t = re.sub(r"<[^>]+>", " ", title)
            clean_t = re.sub(r"\s+", " ", clean_t).strip()
            if len(clean_t) < 12:
                continue
            full_u = urllib.parse.urljoin("https://www.cert-in.org.in/", href)
            if full_u in seen:
                continue
            seen.add(full_u)
            sev = "CRITICAL" if any(k in clean_t.lower() for k in ("critical", "zero-day", "remote code", "rce")) else "HIGH"
            advisories.append({
                "title": clean_t[:160],
                "url": full_u,
                "severity": sev,
                "sectors": tag_nciipc_sector(clean_t),
                "source": "CERT-In Official",
            })
            if len(advisories) >= limit:
                break
    except Exception:
        pass

    # Source B: Verified CERT-In Google News RSS fallback
    if len(advisories) < limit:
        try:
            rss_u = "https://news.google.com/rss/search?q=%22CERT-In%22+(advisory+OR+vulnerability+OR+warning)&hl=en-IN&gl=IN&ceid=IN:en"
            req = urllib.request.Request(rss_u, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=7) as r:
                xml_txt = r.read(500000).decode("utf-8", "ignore")
            root = ET.fromstring(xml_txt)
            for item in root.findall(".//item"):
                t_el, l_el = item.find("title"), item.find("link")
                clean_t = (t_el.text or "").strip() if t_el is not None else ""
                link = (l_el.text or "").strip() if l_el is not None else ""
                if not clean_t or not link or link in seen:
                    continue
                seen.add(link)
                sev = "CRITICAL" if any(k in clean_t.lower() for k in ("critical", "high-risk", "high severity", "zero-day", "chrome", "android")) else "HIGH"
                advisories.append({
                    "title": clean_t[:160],
                    "url": link,
                    "severity": sev,
                    "sectors": tag_nciipc_sector(clean_t),
                    "source": "CERT-In Advisory Feed",
                })
                if len(advisories) >= limit:
                    break
        except Exception:
            pass

    return advisories

def score_url(target_url: str) -> dict:
    raw = (target_url or "").strip()
    norm = raw if raw.startswith(("http://", "https://")) else f"https://{raw}"
    verdict = scan_url_3layer(norm, use_feeds=False, use_rdap=False)
    low = (verdict or "").lower()
    if "ssrf protection" in low:
        return {"url": norm, "status": "BLOCK", "risk": 100, "reason": verdict}
    if "cyber threat" in low:
        high_tlds = (".xyz", ".top", ".tk", ".buzz", ".click", ".gq", ".ml")
        phish_kw = ("kyc", "verify", "update", "login", "suspend", "reward", "claim")
        if any(t in low for t in high_tlds) or any(k in low for k in phish_kw):
            return {"url": norm, "status": "BLOCK", "risk": 85, "reason": verdict}
        return {"url": norm, "status": "CAUTION", "risk": 75, "reason": verdict}
    return {"url": norm, "status": "SAFE", "risk": 15, "reason": verdict or "No immediate threat indicators found."}

