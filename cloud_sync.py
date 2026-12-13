import re
import sqlite3
import urllib.parse
import urllib.request
import feedparser
from reach import build_public_site

DB_FILE = "rakshanet.db"
FEEDS = [
    ("PIB Official", "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3"),
    ("The Hindu", "https://www.thehindu.com/news/national/feeder/default.rss"),
    ("Indian Express", "https://indianexpress.com/section/india/feed/"),
    ("DD News YouTube", "https://www.youtube.com/feeds/videos.xml?channel_id=UCKwucPzHZ7zCUIf7If-Wo1g"),
    ("PIB FactCheck", "https://news.google.com/rss/search?q=site:factcheck.pib.gov.in&hl=en-IN&gl=IN&ceid=IN:en"),
    ("BOOMLive IFCN", "https://news.google.com/rss/search?q=site:boomlive.in+fact+check&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Factly IFCN", "https://news.google.com/rss/search?q=site:factly.in+fact+check&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Vishvas IFCN", "https://news.google.com/rss/search?q=site:vishvasnews.com+fact+check&hl=en-IN&gl=IN&ceid=IN:en"),
]
KEYWORDS = [
    "Indian Army",
    "LOC border",
    "LAC Ladakh",
    "DRDO missile",
    "PIB Fact Check",
    "India fake video",
    "India GDP World Bank",
    "RBI UPI scam",
    "cyber honeytrap India",
]
PLATFORMS = [
    ("X", "site:x.com (India OR \"Indian Army\" OR fake OR misleading)"),
    ("Instagram", "site:instagram.com (India OR \"Look at India\" OR fake)"),
    ("YouTube", "site:youtube.com (\"India fake\" OR \"Indian Army\" OR \"anti-India\")"),
]
TG_CHANNELS = ["PIBFactCheck"]

conn = sqlite3.connect(DB_FILE)
conn.execute("CREATE TABLE IF NOT EXISTS seen_urls (url TEXT UNIQUE, title TEXT, risk_hint TEXT)")
conn.execute("CREATE TABLE IF NOT EXISTS keywords (kw TEXT UNIQUE)")
conn.execute("CREATE TABLE IF NOT EXISTS narratives (id INTEGER PRIMARY KEY AUTOINCREMENT, claim TEXT UNIQUE, source_type TEXT, counter_fact TEXT, proof_url TEXT)")
conn.execute("CREATE TABLE IF NOT EXISTS watchlist (id INTEGER PRIMARY KEY AUTOINCREMENT, claim TEXT UNIQUE, source_url TEXT, checks INTEGER DEFAULT 0, status TEXT DEFAULT 'PENDING', created_at DATETIME DEFAULT CURRENT_TIMESTAMP)")

for kw in KEYWORDS:
    try:
        conn.execute("INSERT OR IGNORE INTO keywords (kw) VALUES (?)", (kw,))
        feed = feedparser.parse(f"https://news.google.com/rss/search?q={urllib.parse.quote(kw)}&hl=en-IN&gl=IN&ceid=IN:en")
        for e in feed.entries[:2]:
            conn.execute("INSERT OR IGNORE INTO seen_urls (url, title, risk_hint) VALUES (?, ?, ?)", (e.link, e.title, "STANDARD"))
    except Exception:
        pass

for name, url in FEEDS:
    try:
        for e in feedparser.parse(url).entries[:3]:
            conn.execute("INSERT OR IGNORE INTO seen_urls (url, title, risk_hint) VALUES (?, ?, ?)", (e.link, f"{e.title} - {name}", "STANDARD"))
    except Exception:
        pass

platform_hits = []
for pname, pq in PLATFORMS:
    try:
        feed = feedparser.parse(f"https://news.google.com/rss/search?q={urllib.parse.quote(pq)}&hl=en-IN&gl=IN&ceid=IN:en")
        for e in feed.entries[:2]:
            words = set(re.findall(r"[a-zA-Z]{4,}", e.title.lower())) - {"india", "indian", "video", "fake", "news", "https", "watch"}
            platform_hits.append((pname, e.link, e.title, words))
    except Exception:
        pass

for ch in TG_CHANNELS:
    try:
        req = urllib.request.Request(f"https://t.me/s/{ch}", headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(req, timeout=8).read().decode("utf-8", "ignore")
        msgs = re.findall(r'tgme_widget_message_text[^>]*>(.*?)</div>', html, re.S)
        for m in msgs[-3:]:
            clean = re.sub(r"<[^>]+>", " ", m).strip()
            clean = " ".join(clean.split())[:140]
            if len(clean) > 20:
                words = set(re.findall(r"[a-zA-Z]{4,}", clean.lower())) - {"india", "indian", "video", "fake", "fact", "check"}
                platform_hits.append(("Telegram", f"https://t.me/s/{ch}", f"{clean} - Telegram/{ch}", words))
    except Exception:
        pass
for i, (pname, link, title, words) in enumerate(platform_hits):
    other_platforms = {op for j, (op, _, _, ow) in enumerate(platform_hits) if j != i and op != pname and len(words & ow) >= 2}
    hint = "HIGH ALERT" if other_platforms else pname
    conn.execute("INSERT OR IGNORE INTO seen_urls (url, title, risk_hint) VALUES (?, ?, ?)", (link, f"[{pname}] {title}", hint))

conn.commit()

def _push_cloudsync_to_supabase(db_conn):
    import json, os, time, urllib.request
    su = os.environ.get("SUPABASE_URL", "").strip().split("/rest/")[0].rstrip("/")
    sk = (os.environ.get("SUPABASE_SERVICE_KEY", "") or os.environ.get("SUPABASE_KEY", "")).strip()
    if not su or not sk:
        print("[CloudSync] SUPABASE_URL/KEY not set; skipping remote ledger sync.")
        return
    rows = db_conn.execute(
        "SELECT url, title, risk_hint FROM seen_urls ORDER BY rowid DESC LIMIT 15"
    ).fetchall()
    pushed = 0
    for url, title, risk_hint in rows:
        verdict = "ALERT" if "HIGH" in str(risk_hint or "").upper() else "MONITOR"
        payload = {
            "claim": str(title or "")[:240],
            "verdict": verdict,
            "summary": f"Autonomous Radar Detection ({risk_hint})",
            "proof_url": str(url or "")[:500],
            "ts": int(time.time()),
        }
        try:
            req = urllib.request.Request(
                f"{su}/rest/v1/ledger",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "apikey": sk,
                    "Authorization": f"Bearer {sk}",
                    "Content-Type": "application/json",
                    "Prefer": "return=minimal",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=8):
                pushed += 1
        except Exception as _sb_err:
            print(f"[CloudSync][ERROR] Supabase ledger POST failed: {_sb_err}", flush=True)
    print(f"[CloudSync] Synced {pushed} radar items directly to Supabase ledger (zero git push)!")

try:
    from cyber_shield import scan_crtsh_typosquats
    _ct_hits = scan_crtsh_typosquats(max_brands=4)
    if _ct_hits:
        _su = os.environ.get("SUPABASE_URL", "").strip().split("/rest/")[0].rstrip("/")
        _sk = (os.environ.get("SUPABASE_SERVICE_KEY", "") or os.environ.get("SUPABASE_KEY", "")).strip()
        for _h in _ct_hits[:5]:
            conn.execute(
                "INSERT OR IGNORE INTO seen_urls (url, title, risk_hint) VALUES (?, ?, ?)",
                (f"https://{_h['domain']}", f"[PRE-ATTACK CT RADAR] Lookalike SSL cert for {_h['brand'].upper()}: {_h['domain']} (Risk {_h['risk']}/100)", "HIGH ALERT"),
            )
            if _su and _sk:
                _payload = json.dumps({
                    "verdict": "CYBER THREAT",
                    "summary": f"[PRE-ATTACK CT] Fake {_h['brand'].upper()} SSL domain: {_h['domain']} ({_h['risk']}/100)"[:220],
                    "proof_url": f"https://crt.sh/?q={urllib.parse.quote(_h['domain'])}",
                    "ts": int(time.time()),
                }).encode("utf-8")
                _req = urllib.request.Request(
                    f"{_su}/rest/v1/ledger",
                    data=_payload,
                    headers={"apikey": _sk, "Authorization": f"Bearer {_sk}", "Content-Type": "application/json"},
                    method="POST",
                )
                try: urllib.request.urlopen(_req, timeout=6)
                except Exception: pass
        conn.commit()
        print(f"[CT-Radar] Caught {len(_ct_hits)} pre-attack lookalike SSL certs!", flush=True)
except Exception as _cte:
    print("[CT-Radar]", _cte, flush=True)
try:
    from cyber_shield import fetch_certin_advisories
    _certs = fetch_certin_advisories(limit=4)
    if _certs:
        _su = os.environ.get("SUPABASE_URL", "").strip().split("/rest/")[0].rstrip("/")
        _sk = (os.environ.get("SUPABASE_SERVICE_KEY", "") or os.environ.get("SUPABASE_KEY", "")).strip()
        for _c in _certs[:3]:
            _sec = ", ".join(_c["sectors"][:2])
            conn.execute(
                "INSERT OR IGNORE INTO seen_urls (url, title, risk_hint) VALUES (?, ?, ?)",
                (_c["url"], f"[CERT-IN | {_c['severity']} | NCIIPC: {_sec}] {_c['title']}", _c["severity"]),
            )
            if _su and _sk:
                _payload = json.dumps({
                    "verdict": "CERT-IN ADVISORY",
                    "summary": f"[{_c['severity']} | NCIIPC: {_sec}] {_c['title']}"[:220],
                    "proof_url": _c["url"][:300],
                    "ts": int(time.time()),
                }).encode("utf-8")
                _req = urllib.request.Request(
                    f"{_su}/rest/v1/ledger",
                    data=_payload,
                    headers={"apikey": _sk, "Authorization": f"Bearer {_sk}", "Content-Type": "application/json"},
                    method="POST",
                )
                try: urllib.request.urlopen(_req, timeout=6)
                except Exception: pass
        conn.commit()
        print(f"[CERT-In] Synced {len(_certs)} NCIIPC-tagged advisories!", flush=True)
except Exception as _ce:
    print("[CERT-In]", _ce, flush=True)
try:
    from warfare_shield import fetch_autonomous_warfare_radar
    _w_items = fetch_autonomous_warfare_radar(limit=4)
    for _wi in _w_items:
        conn.execute(
            "INSERT OR IGNORE INTO seen_urls (url, title, risk_hint) VALUES (?, ?, ?)",
            (_wi["url"], f"[{_wi['source']}] {_wi['title']}", "WATCH"),
        )
    conn.commit()
    print(f"[Narrative-Radar] Synced {len(_w_items)} GDELT/Reddit/PIB items!", flush=True)
except Exception as _we:
    print("[Narrative-Radar]", _we, flush=True)
_push_cloudsync_to_supabase(conn)
conn.close()
print("[CloudSync] Cross-Platform Radar updated cleanly without docs/index.html git push!")


# Auto-inject RakshaNet Live Verifier Widget
try:
    import os as _ow, re as _rw
    import os as _os, re as _re
    if _os.path.exists("docs/rn_widget.html"):
        _rw = open("docs/rn_widget.html", encoding="utf-8").read()
        html = _re.sub(r"\n?<!-- RN_WIDGET_START -->.*?<!-- RN_WIDGET_END -->\n?", "", html, flags=_re.S)
        _rm = _re.search(r'<div[^>]*>[^<]*Home\s*(?:›|&rsaquo;|&#8250;|&gt;|>)[^<]*India', html, _re.I)
        _rb = "\n<!-- RN_WIDGET_START -->\n" + _rw + "\n<!-- RN_WIDGET_END -->\n"
        html = (html[:_rm.start()] + _rb + html[_rm.start():]) if _rm else html.replace("<body>", "<body>" + _rb, 1)
except Exception:
    pass

# === RN_ATEXIT_HOOK ===
import atexit as _rn_atexit, os as _rn_os, re as _rn_re
def _rn_post_sync():
    if _rn_os.path.exists("docs/rn_widget.html") and _rn_os.path.exists("docs/index.html"):
        _w = open("docs/rn_widget.html", encoding="utf-8").read()
        _s = open("docs/index.html", encoding="utf-8").read()
        _s = _rn_re.sub(r"\n?<!-- RN_WIDGET_START -->.*?<!-- RN_WIDGET_END -->\n?", "", _s, flags=_rn_re.S)
        _m = _rn_re.search(r'<div[^>]*>[^<]*Home\s*(?:›|&rsaquo;|&#8250;|&gt;|>)[^<]*India', _s, _rn_re.I)
        _b = "\n<!-- RN_WIDGET_START -->\n" + _w + "\n<!-- RN_WIDGET_END -->\n"
        _s = (_s[:_m.start()] + _b + _s[_m.start():]) if _m else _s.replace("<body>", "<body>" + _b, 1)
        open("docs/index.html", "w", encoding="utf-8").write(_s)
_rn_atexit.register(_rn_post_sync)
# === /RN_ATEXIT_HOOK ===
