import json, os, re, urllib.parse, urllib.request
from datetime import datetime, timezone

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip().split("/rest/")[0].rstrip("/")
SUPABASE_KEY = (os.environ.get("SUPABASE_SERVICE_KEY", "") or os.environ.get("SUPABASE_KEY", "")).strip()
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()

SEARCH_QUERIES = [
    'site:youtube.com "India dirty" OR "India slums reality" OR "worst country India"',
    'site:youtube.com "anti-India" OR "racism against Indians" OR "India propaganda"',
    'site:youtube.com "India economy collapse" OR "Indian army fake" OR "India scam country"',
]

def _sb_req(path, method="GET", body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/{path}",
        data=data,
        headers={
            "apikey": SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        },
        method=method,
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        raw = r.read().decode("utf-8", "ignore").strip()
        return json.loads(raw) if raw else None

def _discover_youtube_ids(limit=8):
    found = []
    seen = set()
    for q in SEARCH_QUERIES:
        rss = "https://news.google.com/rss/search?q=" + urllib.parse.quote(q) + "&hl=en-IN&gl=IN&ceid=IN:en"
        try:
            req = urllib.request.Request(rss, headers={"User-Agent": "RakshaNet-Scanner/1.0"})
            xml = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "ignore")
            for m in re.finditer(r"(?:youtube\.com/(?:watch\?v=|shorts/)|youtu\.be/)([A-Za-z0-9_-]{11})", xml):
                vid = m.group(1)
                if vid not in seen:
                    seen.add(vid)
                    found.append(vid)
                    if len(found) >= limit:
                        return found
        except Exception as e:
            print(f"[SCANNER] RSS skip: {e}", flush=True)
    return found

def _fetch_transcript(video_id):
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        if hasattr(YouTubeTranscriptApi, "get_transcript"):
            segs = YouTubeTranscriptApi.get_transcript(video_id, languages=["en", "en-IN", "hi"])
            return " ".join(s.get("text", "") for s in segs)[:7000]
        api = YouTubeTranscriptApi()
        segs = api.fetch(video_id, languages=["en", "en-IN", "hi"])
        return " ".join(getattr(s, "text", "") for s in segs)[:7000]
    except Exception:
        return ""

def _groq_analyze(video_id, transcript):
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY not set in GitHub Secrets")
    sys_prompt = (
        "You are an expert Investigative Fact-Checker, Geopolitical Analyst, and YouTube Content Strategist for RakshaNet India. "
        "Scan the YouTube video transcript for anti-India narrative, fake news, half-truths, racism, or selective poverty/slum bias. "
        "If the video is balanced/neutral, return {\"trigger\": false}. "
        "If biased/fake, split the counter-analysis into complete Parts (Part 1, Part 2, max 3 parts; ~45-58 sec spoken each). "
        "STRICT RULE: NO INCOMPLETE TOPICS — finish each topic completely inside its part before starting the next topic in the next part. "
        "Tone: Confident, respectful, data-driven, YouTube-monetization safe (no personal attacks). "
        "Return ONLY valid JSON: {\"trigger\": true, \"parts\": [{\"part_num\": 1, \"title\": \"...\", \"duration\": \"55s\", "
        "\"topics\": \"...\", \"claim\": \"...\", \"counter\": \"...\", \"visual_cues\": \"...\", \"outro\": \"...\"}]}"
    )
    payload = {
        "model": "openai/gpt-oss-120b",
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": f"YouTube Video ID: {video_id}\nTranscript:\n{transcript[:5500]}"},
        ],
        "temperature": 0.2,
    }
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as r:
        txt = json.loads(r.read().decode("utf-8"))["choices"][0]["message"]["content"]
    m = re.search(r"\{.*\}", txt, re.S)
    return json.loads(m.group(0)) if m else {"trigger": False}

def main():
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise SystemExit("SUPABASE_URL or SUPABASE_KEY missing")
    vids = _discover_youtube_ids(limit=8)
    print(f"[SCANNER] Discovered {len(vids)} candidate YouTube videos", flush=True)
    queued = 0
    for vid in vids:
        if queued >= 3:
            break
        tr = _fetch_transcript(vid)
        if len(tr) < 180:
            continue
        try:
            res = _groq_analyze(vid, tr)
        except Exception as e:
            print(f"[SCANNER] Groq error on {vid}: {e}", flush=True)
            continue
        if not res.get("trigger"):
            print(f"[SCANNER] Neutral/Skip: {vid}", flush=True)
            continue
        parts = (res.get("parts") or [])[:3]
        yt_url = f"https://www.youtube.com/watch?v={vid}"
        for p in parts:
            pnum = p.get("part_num", 1)
            ptitle = f"[NARRATIVE COUNTER | Part {pnum}] {str(p.get('title', 'Fact Check'))[:140]}"
            pfact = f"{p.get('counter', '')} {p.get('outro', '')}".strip()[:900]
            _sb_req("jobs", method="POST", body={
                "job_type": "youtube_short",
                "payload": {"claim": ptitle, "fact": pfact, "purl": yt_url},
                "status": "pending",
            })
            queued += 1
            print(f"[SCANNER] Queued Part {pnum} for {vid}: {ptitle[:70]}", flush=True)
    print(f"[SCANNER] Done. Total counter parts queued: {queued}", flush=True)

if __name__ == "__main__":
    main()
