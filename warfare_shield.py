import json
import os
import re
import sqlite3
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

DB_FILE = os.getenv("DB_FILE", "rakshanet.db")

CRISIS_TERMS = (
    "missile", "airstrike", "air strike", "drone", "border", "loc", "lac",
    "army", "navy", "air force", "iaf", "ceasefire", "shelling", "attack",
    "blast", "explosion", "war", "troops", "convoy", "shootdown", "captured",
    "operation", "curfew", "blackout", "riot", "evacuation",
)

GAMING_INDICATORS = (
    "arma 3", "arma3", "dcs world", "war thunder", "call of duty", "battlefield",
    "gameplay", "simulator", "modded", "virtual", "flight sim", "render",
)

AI_SOFTWARE_TAGS = (
    "midjourney", "dall-e", "dalle", "stable diffusion", "comfyui", "automatic1111",
    "grok", "sora", "runway", "firefly", "photoshop", "generative", "kling", "pika",
)


def analyze_crisis_claim(text: str) -> dict:
    tl = (text or "").lower()
    is_crisis = any(k in tl for k in CRISIS_TERMS)
    gaming_hits = [g for g in GAMING_INDICATORS if g in tl]
    flags = []
    risk = 10
    if gaming_hits and is_crisis:
        risk += 65
        flags.append(f"Gaming/Simulator keywords ({', '.join(gaming_hits[:2])}) mixed with real-world crisis claim")
    if is_crisis and any(w in tl for w in ("breaking", "exclusive", "viral", "shocking", "just now", "100% real")):
        risk += 15
        flags.append("High-urgency sensational framing — requires PIB/MoD verification")
    return {"is_crisis": is_crisis, "risk": min(100, risk), "flags": flags}


def analyze_photo_forensics(img_path: str, caption: str = "") -> dict:
    from PIL import Image, ExifTags
    flags = []
    risk = 10
    meta_summary = []
    try:
        with Image.open(img_path) as im:
            info = getattr(im, "info", {}) or {}
            for k, v in info.items():
                vs = str(v)[:200]
                if any(ai in vs.lower() for ai in AI_SOFTWARE_TAGS) or any(ai in str(k).lower() for ai in AI_SOFTWARE_TAGS):
                    risk += 55
                    flags.append(f"AI/Editing metadata tag detected ({k}: {vs[:60]})")
            exif = im.getexif()
            if exif:
                for tag_id, val in exif.items():
                    tname = ExifTags.TAGS.get(tag_id, str(tag_id))
                    sval = str(val)[:120]
                    if tname in ("Software", "Artist", "ImageDescription", "UserComment"):
                        meta_summary.append(f"{tname}={sval}")
                        if any(ai in sval.lower() for ai in AI_SOFTWARE_TAGS):
                            risk += 55
                            flags.append(f"EXIF {tname} shows AI/edit software: {sval[:50]}")
                    if tname in ("DateTimeOriginal", "DateTimeDigitized", "DateTime"):
                        meta_summary.append(f"{tname}={sval}")
                        m = re.match(r"(\d{4})[:\-](\d{2})", sval)
                        if m:
                            yr = int(m.group(1))
                            cur_yr = datetime.now(timezone.utc).year
                            if yr < cur_yr - 1 and any(k in (caption or "").lower() for k in CRISIS_TERMS + ("today", "breaking", "just now")):
                                risk += 45
                                flags.append(f"Old photo date ({sval[:10]}) paired with recent/breaking claim")
    except Exception as _e:
        meta_summary.append(f"EXIF_ERR:{_e}")

    c_res = analyze_crisis_claim(caption)
    risk = min(100, risk + (c_res["risk"] - 10))
    flags.extend(c_res["flags"])
    return {"risk": risk, "flags": flags, "meta": meta_summary[:5]}


def analyze_video_forensics(video_path: str, caption: str = "") -> dict:
    import imagehash
    from PIL import Image
    flags = []
    risk = 10
    keyframe_paths = []
    ph_matches = 0
    try:
        dur = 0.0
        try:
            out = subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", video_path],
                stderr=subprocess.DEVNULL, timeout=8,
            ).decode().strip()
            dur = float(out) if out else 0.0
        except Exception:
            dur = 0.0

        stamps = [max(0.5, dur * pct) for pct in (0.10, 0.35, 0.65, 0.85)] if dur > 4 else [0.5]
        conn = sqlite3.connect(DB_FILE)
        conn.execute("CREATE TABLE IF NOT EXISTS video_hashes (phash TEXT UNIQUE, label TEXT)")

        for idx, ts in enumerate(stamps):
            kf = os.path.join(tempfile.gettempdir(), f"rn_kf_{uuid.uuid4().hex}_{idx}.jpg")
            keyframe_paths.append(kf)
            subprocess.run(
                ["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", video_path, "-vframes", "1", "-q:v", "5", kf],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
            )
            if not os.path.exists(kf):
                continue
            with Image.open(kf) as im:
                ph = str(imagehash.phash(im.convert("L")))
                if conn.execute("SELECT 1 FROM video_hashes WHERE phash=?", (ph,)).fetchone():
                    ph_matches += 1
                # Check night-vision green / synthetic HUD dominance
                small = im.convert("RGB").resize((64, 64))
                px = list(small.getdata())
                green_dom = sum(1 for r, g, b in px if g > r + 25 and g > b + 25) / len(px)
                if green_dom > 0.55 and any(k in (caption or "").lower() for k in CRISIS_TERMS):
                    risk += 25
                    flags.append("Night-vision/green-tint simulator visual pattern detected")
                try:
                    import cv2, numpy as np
                    arr = cv2.imread(kf, cv2.IMREAD_GRAYSCALE)
                    if arr is not None:
                        lap_var = float(cv2.Laplacian(arr, cv2.CV_64F).var())
                        if lap_var < 18.0:
                            risk += 20
                            flags.append(f"Over-smoothed/synthetic frame texture (sharpness={lap_var:.1f})")
                except Exception:
                    pass
        conn.close()

        if ph_matches > 0:
            risk += 45
            flags.append(f"Recycled clip: {ph_matches} keyframe(s) matched prior debunked video hash")

        # Audio deepfake/synthetic silence signal check via ffmpeg volumedetect
        try:
            ares = subprocess.run(
                ["ffmpeg", "-i", video_path, "-t", "20", "-af", "volumedetect", "-f", "null", "-"],
                capture_output=True, text=True, timeout=12,
            )
            m_mean = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", ares.stderr)
            m_max = re.search(r"max_volume:\s*([-\d.]+)\s*dB", ares.stderr)
            if m_mean and m_max:
                dyn_range = float(m_max.group(1)) - float(m_mean.group(1))
                if dyn_range < 6.0 and float(m_mean.group(1)) > -45.0:
                    risk += 20
                    flags.append(f"Flat/compressed synthetic voice dynamics (range={dyn_range:.1f} dB)")
        except Exception:
            pass

        c_res = analyze_crisis_claim(caption)
        risk = min(100, risk + (c_res["risk"] - 10))
        flags.extend(c_res["flags"])
    finally:
        for kf in keyframe_paths:
            if os.path.exists(kf):
                try: os.remove(kf)
                except Exception: pass

    return {"risk": min(100, risk), "flags": list(dict.fromkeys(flags))[:6], "duration_s": round(dur, 1)}


def scan_remote_video_url(video_url: str, caption: str = "") -> dict:
    tmp_vid = os.path.join(tempfile.gettempdir(), f"rn_vid_{uuid.uuid4().hex}.mp4")
    try:
        cmd = [
            "yt-dlp", "--no-playlist", "--max-filesize", "25M",
            "-f", "mp4[height<=480]/worst[ext=mp4]/best[filesize<25M]",
            "-o", tmp_vid, video_url,
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45)
        if not os.path.exists(tmp_vid) or os.path.getsize(tmp_vid) == 0:
            return {"ok": False, "error": "Could not fetch video (private/too large >25MB). Check caption/claim instead."}
        res = analyze_video_forensics(tmp_vid, caption)
        res["ok"] = True
        return res
    except Exception as _e:
        return {"ok": False, "error": str(_e)[:120]}
    finally:
        if os.path.exists(tmp_vid):
            try: os.remove(tmp_vid)
            except Exception: pass


def fetch_autonomous_warfare_radar(limit: int = 8) -> list:
    items = []
    seen = set()

    # 1) GDELT Global News API (₹0, no key)
    try:
        gq = urllib.parse.quote("(India OR Indian Army OR border OR cyberattack) (fake OR viral OR fact check OR disinformation)")
        g_url = f"https://api.gdeltproject.org/api/v2/doc/doc?query={gq}&mode=ArtList&maxrecords=6&format=json&sort=DateDesc"
        req = urllib.request.Request(g_url, headers={"User-Agent": "RakshaNet-Radar/1.0"})
        with urllib.request.urlopen(req, timeout=7) as r:
            data = json.loads(r.read(300000).decode("utf-8", "ignore"))
        for art in data.get("articles", []):
            t = (art.get("title") or "").strip()
            u = (art.get("url") or "").strip()
            if t and u and u not in seen:
                seen.add(u)
                items.append({"source": "GDELT Global", "title": t[:150], "url": u})
    except Exception:
        pass

    # 2) Reddit India / Defence RSS (₹0)
    for sub in ("IndianDefense", "india"):
        if len(items) >= limit:
            break
        try:
            r_url = f"https://www.reddit.com/r/{sub}/new/.rss?limit=5"
            req = urllib.request.Request(r_url, headers={"User-Agent": "RakshaNet-India-Monitor/1.0"})
            with urllib.request.urlopen(req, timeout=6) as r:
                xml_txt = r.read(300000).decode("utf-8", "ignore")
            root = ET.fromstring(xml_txt)
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            for entry in root.findall("atom:entry", ns)[:4]:
                t_el = entry.find("atom:title", ns)
                l_el = entry.find("atom:link", ns)
                t = (t_el.text or "").strip() if t_el is not None else ""
                u = (l_el.attrib.get("href", "") if l_el is not None else "").strip()
                if t and u and u not in seen and any(k in t.lower() for k in CRISIS_TERMS + ("fake", "scam", "fact", "viral", "ai")):
                    seen.add(u)
                    items.append({"source": f"Reddit r/{sub}", "title": t[:150], "url": u})
        except Exception:
            pass

    # 3) PIB / Defence Official RSS fallback
    if len(items) < limit:
        try:
            rss_u = "https://news.google.com/rss/search?q=(PIB+Fact+Check+OR+Ministry+of+Defence+India+fake+video)&hl=en-IN&gl=IN&ceid=IN:en"
            req = urllib.request.Request(rss_u, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=7) as r:
                root = ET.fromstring(r.read(300000).decode("utf-8", "ignore"))
            for it in root.findall(".//item")[:5]:
                t = (it.findtext("title") or "").strip()
                u = (it.findtext("link") or "").strip()
                if t and u and u not in seen:
                    seen.add(u)
                    items.append({"source": "PIB / Defence Feed", "title": t[:150], "url": u})
        except Exception:
            pass

    return items[:limit]


import math
from collections import Counter

FAULTLINE_TERMS = (
    "boycott", "ban community", "civil war", "divide", "secede", "separatist",
    "north vs south", "language war", "caste war", "religious riot", "fake video",
)

OFFICIAL_STATS_VAULT = {
    "upi_npci": {
        "triggers": ("upi", "npci", "gpay", "phonepe", "paytm", "upi tax", "upi fee", "upi charge", "upi ban"),
        "fact_en": "NPCI & RBI have NOT imposed any general P2P UPI transaction tax for citizens; verify circular updates only at npci.org.in and rbi.org.in.",
        "fact_hi": "NPCI aur RBI ne aam nagrikon ke liye UPI par koi naya tax ya charge nahi lagaya hai; sahi jankari ke liye sirf npci.org.in aur rbi.org.in dekhein.",
        "source": "https://www.npci.org.in",
    },
    "rbi_banking": {
        "triggers": ("rbi", "bank freeze", "bank collapse", "note ban", "500 note", "2000 note", "atm closed", "rupee crash"),
        "fact_en": "Verify all currency, bank solvency, and KYC rules strictly via official RBI Press Releases (rbi.org.in) rather than WhatsApp forwards.",
        "fact_hi": "Currency notes, bank rules ya KYC ki kisi bhi khabar par vishwas karne se pehle sirf RBI ki official website rbi.org.in check karein.",
        "source": "https://www.rbi.org.in",
    },
    "imf_economy": {
        "triggers": ("imf", "gdp", "recession", "india default", "economy collapse", "forex"),
        "fact_en": "Cross-check macroeconomic forecasts and India GDP data directly on IMF Country Data (imf.org/en/Countries/IND) and Ministry of Finance.",
        "fact_hi": "Bharat ki GDP aur economy ke sahi aankde sidha IMF (imf.org/en/Countries/IND) aur PIB Fact Check par dekhein.",
        "source": "https://www.imf.org/en/Countries/IND",
    },
    "isro_space": {
        "triggers": ("isro", "chandrayaan", "gaganyaan", "aditya", "satellite fail", "rocket crash"),
        "fact_en": "Verify Indian space mission telemetry and official updates strictly via ISRO official portal (isro.gov.in).",
        "fact_hi": "ISRO ke kisi bhi space mission ki sahi aur official jankari sirf isro.gov.in par check karein.",
        "source": "https://www.isro.gov.in",
    },
}


def _tfidf_cosine(a: str, b: str) -> float:
    ta = re.findall(r"[a-z0-9]{3,}", (a or "").lower())
    tb = re.findall(r"[a-z0-9]{3,}", (b or "").lower())
    if not ta or not tb:
        return 0.0
    ca, cb = Counter(ta), Counter(tb)
    vocab = set(ca) | set(cb)
    dot = sum(ca[w] * cb[w] for w in vocab)
    na = math.sqrt(sum(v * v for v in ca.values()))
    nb = math.sqrt(sum(v * v for v in cb.values()))
    return round(dot / (na * nb), 3) if (na and nb) else 0.0


def detect_bot_cluster(messages: list) -> dict:
    clean = [str(m).strip() for m in (messages or []) if len(str(m).strip()) >= 12]
    if len(clean) < 2:
        return {"coordinated": False, "similarity": 0.0, "faultline": False, "flags": []}
    sims = []
    for i in range(len(clean)):
        for j in range(i + 1, len(clean)):
            sims.append(_tfidf_cosine(clean[i], clean[j]))
    max_sim = max(sims) if sims else 0.0
    avg_sim = round(sum(sims) / len(sims), 3) if sims else 0.0
    joined = " ".join(clean).lower()
    fault_hits = [f for f in FAULTLINE_TERMS if f in joined]
    flags = []
    if max_sim >= 0.75:
        flags.append(f"Coordinated TF-IDF copy-paste cluster detected (similarity={max_sim})")
    if fault_hits:
        flags.append(f"Faultline/wedge amplification keywords: {', '.join(fault_hits[:3])}")
    return {
        "coordinated": max_sim >= 0.75,
        "similarity": max_sim,
        "avg_similarity": avg_sim,
        "faultline": bool(fault_hits),
        "flags": flags,
    }


def check_economic_fud(text: str) -> dict:
    tl = (text or "").lower()
    for key, info in OFFICIAL_STATS_VAULT.items():
        if any(t in tl for t in info["triggers"]):
            return {
                "matched": True,
                "category": key,
                "fact_en": info["fact_en"],
                "fact_hi": info["fact_hi"],
                "official_source": info["source"],
            }
    return {"matched": False, "category": "", "fact_en": "", "fact_hi": "", "official_source": "https://factcheck.pib.gov.in/"}


def build_counter_kit(claim: str, fact: str = "", proof_url: str = "") -> dict:
    fud = check_economic_fud(claim)
    fact_en = fact or fud["fact_en"] or "No official confirmation found in PIB, RBI, or government portals; verify before forwarding."
    fact_hi = fud["fact_hi"] or "Is daawe ki koi official pushti PIB ya sarkari portal par nahi mili hai; bina jaanche share na karein."
    src = proof_url or fud["official_source"]
    x_note = f"Context: This claim lacks official verification. Official source: {src} #FactCheck"[:275]
    schema_ld = {
        "@context": "https://schema.org",
        "@type": "ClaimReview",
        "url": "https://devanshshukla938.github.io/RakshaNet/",
        "claimReviewed": (claim or "")[:200],
        "author": {"@type": "Organization", "name": "RakshaNet India (Devansh Shukla)"},
        "reviewRating": {"@type": "Rating", "ratingValue": "1", "bestRating": "5", "alternateName": "Unverified / Disputed"},
        "itemReviewed": {"@type": "CreativeWork", "citation": src},
    }
    kit_text = (
        f"=== RAKSHANET EN/HI COUNTER-KIT ===\n"
        f"[EN Script] Claim: {claim[:120]}\nFact: {fact_en}\nSource: {src}\n\n"
        f"[HI Script] Daawa: {claim[:120]}\nSach: {fact_hi}\n\n"
        f"[X Community Note (<280c)]\n{x_note}\n\n"
        f"[Zero-Engagement Policy]\nDo NOT quote-tweet, comment, or argue (that boosts the algorithm). "
        f"Use platform 'Report Misinformation' & submit link to @rakshanet_devansh_bot or cybercrime.gov.in (1930)."
    )
    return {
        "claim": claim,
        "fact_en": fact_en,
        "fact_hi": fact_hi,
        "official_source": src,
        "x_community_note": x_note,
        "schema_jsonld": schema_ld,
        "kit_text": kit_text,
    }
