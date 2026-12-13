import json, os, re, urllib.parse, urllib.request
from datetime import datetime, timezone

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = (os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_KEY", "")).strip()
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()

SEARCH_QUERIES = [
    "India dirty slums reality",
    "anti India propaganda exposed",
    "India street food unhygienic worst",
    "why India is failing economy fake",
    "India poverty scam travel warning",
]

YT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Cookie": "SOCS=CAI",
}


def _sb_req(path, method="GET", body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/{path}",
        data=data,
        headers={
            "apikey": SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        },
        method=method,
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        raw = r.read().decode("utf-8", "ignore")
        return json.loads(raw) if raw.strip() else []


def _existing_urls():
    urls = set()
    try:
        rows = _sb_req("jobs?select=payload&order=id.desc&limit=150")
        for r in rows or []:
            p = r.get("payload") or {}
            if isinstance(p, dict) and p.get("purl"):
                urls.add(p["purl"])
    except Exception as e:
        print(f"[SCANNER] Dedup read skip: {e}", flush=True)
    return urls


def _discover_youtube_ids(limit=8):
    seen, found = set(), []
    already = _existing_urls()
    for q in SEARCH_QUERIES:
        url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(q)
        try:
            req = urllib.request.Request(url, headers=YT_HEADERS)
            html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
            ids = re.findall(r'"videoRenderer":\{"videoId":"([A-Za-z0-9_-]{11})"', html)
            if not ids:
                ids = re.findall(r'"videoId":"([A-Za-z0-9_-]{11})"', html)
            for vid in ids:
                yt_url = f"https://www.youtube.com/watch?v={vid}"
                if vid not in seen and yt_url not in already:
                    seen.add(vid)
                    found.append(vid)
                    if len(found) >= limit:
                        return found
        except Exception as e:
            print(f"[SCANNER] Search skip ({q}): {e}", flush=True)
    return found


def _fetch_watch_metadata(video_id):
    try:
        req = urllib.request.Request(f"https://www.youtube.com/watch?v={video_id}", headers=YT_HEADERS)
        html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
        t_m = re.search(r"<title>(.*?)</title>", html, re.S)
        title = re.sub(r"\s*-\s*YouTube\s*$", "", t_m.group(1).strip()) if t_m else ""
        d_m = re.search(r'"shortDescription":"((?:\\.|[^"\\])*)"', html)
        desc = json.loads(f'"{d_m.group(1)}"') if d_m else ""
        combined = f"Title: {title}\nDescription: {desc}".strip()
        return combined
    except Exception as e:
        print(f"[SCANNER] Metadata skip ({video_id}): {e}", flush=True)
        return ""


def _fetch_transcript(video_id):
    tr_text = ""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        if hasattr(YouTubeTranscriptApi, "get_transcript"):
            segs = YouTubeTranscriptApi.get_transcript(video_id, languages=["en", "en-IN", "hi"])
            tr_text = " ".join(
                f"[{int(s.get('start', 0)//60):02d}:{int(s.get('start', 0)%60):02d}] {s.get('text', '')}"
                for s in segs[:700]
            )
        else:
            api = YouTubeTranscriptApi()
            segs = api.fetch(video_id, languages=["en", "en-IN", "hi"])
            tr_text = " ".join(
                f"[{int(getattr(s, 'start', 0)//60):02d}:{int(getattr(s, 'start', 0)%60):02d}] {getattr(s, 'text', '')}"
                for s in list(segs)[:700]
            )
    except Exception as e:
        print(f"[SCANNER] Transcript fallback ({video_id}): {type(e).__name__}", flush=True)

    meta = _fetch_watch_metadata(video_id)
    if len(tr_text) >= 180:
        print(f"[SCANNER] {video_id}: transcript={len(tr_text)} chars", flush=True)
        return f"{meta[:600]}\n\nSpoken Transcript:\n{tr_text}"
    if len(meta) >= 80:
        print(f"[SCANNER] {video_id}: metadata_fallback={len(meta)} chars", flush=True)
        return meta
    return ""


def _groq_analyze(video_id, content):
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY not set in GitHub Secrets")
    sys_prompt = (
        "You are an expert Investigative Fact-Checker, Geopolitical Analyst, and YouTube Content Strategist for RakshaNet India. "
        "Scan the YouTube video transcript/details for anti-India narrative, fake news, half-truths, racism, or selective poverty/slum bias. "
        "If the video is balanced/neutral, return {\"trigger\": false}. "
        "If biased/fake, split the counter-analysis into complete Parts (Part 1, Part 2, max 3 parts; ~45-58 sec spoken each). "
        "STRICT RULE: NO INCOMPLETE TOPICS - finish each topic completely inside its part before starting the next topic in the next part. "
        "Tone: Confident, respectful, data-driven, YouTube-monetization safe (no personal attacks). "
        "Return ONLY valid JSON: {\"trigger\": true, \"parts\": [{\"part_num\": 1, \"title\": \"...\", \"duration\": \"55s\", "
        "\"topics\": \"...\", \"claim\": \"[MM:SS] ...\", \"counter\": \"...\", \"visual_cues\": \"...\", \"outro\": \"...\"}]}"
    )
    payload = {
        "model": "openai/gpt-oss-120b",
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": f"YouTube Video ID: {video_id}\nContent:\n{content[:5500]}"},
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
        content = _fetch_transcript(vid)
        if len(content) < 80:
            continue
        try:
            res = _groq_analyze(vid, content)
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
            claim_note = str(p.get("claim", "")).strip()
            pfact = f"{claim_note} | Counter: {p.get('counter', '')} {p.get('outro', '')}".strip()[:900]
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
