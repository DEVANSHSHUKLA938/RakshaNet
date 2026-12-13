import json, os, re, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone

_raw_sb = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_URL = re.sub(r"/rest/v1/?$", "", _raw_sb)
SUPABASE_KEY = (os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_KEY", "")).strip()
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
YT_CLIENT_ID = os.environ.get("YT_CLIENT_ID", "").strip()
YT_CLIENT_SECRET = os.environ.get("YT_CLIENT_SECRET", "").strip()
YT_REFRESH_TOKEN = os.environ.get("YT_REFRESH_TOKEN", "").strip()

MASTER_QUERIES = [
    # 1. Normal Title / Hidden-Bias Vlogs & Documentaries
    "visiting India for the first time",
    "24 hours in Mumbai Delhi vlog",
    "traveling to India reality vlog",
    "India documentary 2026",
    "foreigner reacts to India",
    "Indian train journey reality",
    # 2. Slums, Hygiene & Poverty-Porn Bias
    "India dirty slums reality",
    "India street food unhygienic worst",
    "Dharavi Mumbai poverty documentary",
    "why is India so dirty polluted",
    "worst places to visit in India",
    # 3. Anti-Indian Racism & Global Stereotypes
    "racism against Indians abroad",
    "anti Indian hate Canada UK US",
    "India scammer stereotype call center",
    "Indian immigrants backlash viral",
    "why people hate India online",
    # 4. Foreign Media, Geopolitics & Border Propaganda
    "BBC DW Al Jazeera India documentary",
    "anti India propaganda exposed",
    "India Kashmir border conflict explained",
    "India elections democracy Western media",
    "India foreign policy Russia China West",
    # 5. Economy, Tech, Defence & Infra Myths
    "why India is failing economy myth",
    "India GDP growth fake or real",
    "India manufacturing vs China reality",
    "India ISRO space program criticism",
    "India defence military analysis",
    # 6. Culture, Safety & Hindi Viral Narratives
    "India solo female travel safety warning",
    "India festivals culture criticism Western",
    "India fake news viral video fact check",
    "Bharat ke khilaf fake news propaganda",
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
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read().decode("utf-8", "ignore")
            return json.loads(raw) if raw.strip() else []
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", "ignore")[:200]
        raise RuntimeError(f"HTTP {e.code} on /rest/v1/{path.split('?')[0]}: {err_body}")


def _existing_urls():
    urls = set()
    try:
        rows = _sb_req("jobs?select=payload&job_type=eq.youtube_short&order=id.desc&limit=150")
        for r in rows or []:
            p = r.get("payload") or {}
            if isinstance(p, dict) and p.get("purl"):
                urls.add(p["purl"])
    except Exception as e:
        print(f"[SCANNER] Dedup read skip: {e}", flush=True)
    return urls


def _discover_trending_queries(max_extra=3):
    extra = []
    rss_url = "https://news.google.com/rss/search?q=" + urllib.parse.quote(
        'India (viral video OR documentary OR propaganda OR racism OR fake news) when:3d'
    ) + "&hl=en-IN&gl=IN&ceid=IN:en"
    try:
        req = urllib.request.Request(rss_url, headers={"User-Agent": "RakshaNet-Scanner/2.0"})
        xml = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "ignore")
        titles = re.findall(r"<title><!\[CDATA\[(.*?)\]\]></title>|<title>(.*?)</title>", xml)
        for t1, t2 in titles[1:]:
            t = re.sub(r"\s*-\s*[^-]+$", "", (t1 or t2).strip())
            words = [w for w in re.findall(r"[A-Za-z0-9]+", t) if len(w) > 2]
            if len(words) >= 4:
                q = " ".join(words[:6])
                if q not in extra:
                    extra.append(q)
                if len(extra) >= max_extra:
                    break
    except Exception as e:
        print(f"[SCANNER] Trending RSS skip: {e}", flush=True)
    return extra


def _active_queries():
    slot = int(datetime.now(timezone.utc).timestamp() // (4 * 3600)) % 5
    base = MASTER_QUERIES[slot * 6 : (slot + 1) * 6]
    trending = _discover_trending_queries(max_extra=3)
    print(f"[SCANNER] Active queries: 6 rotating (slot {slot+1}/5) + {len(trending)} live trending", flush=True)
    if trending:
        print(f"[SCANNER] Live trending topics: {trending}", flush=True)
    return base + trending


def _discover_youtube_ids(limit=10):
    seen, found = set(), []
    already = _existing_urls()
    for q in _active_queries():
        url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(q)
        try:
            req = urllib.request.Request(url, headers=YT_HEADERS)
            html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
            ids = re.findall(r'"videoRenderer":\{"videoId":"([A-Za-z0-9_-]{11})"', html)
            if not ids:
                ids = re.findall(r'"videoId":"([A-Za-z0-9_-]{11})"', html)
            for vid in ids[:3]:
                yt_url = f"https://www.youtube.com/watch?v={vid}"
                if vid not in seen and yt_url not in already:
                    seen.add(vid)
                    found.append(vid)
                    if len(found) >= limit:
                        return found
        except Exception as e:
            print(f"[SCANNER] Search skip ({q}): {e}", flush=True)
    return found


def _yt_access_token():
    if not (YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN):
        return ""
    try:
        data = urllib.parse.urlencode({
            "client_id": YT_CLIENT_ID,
            "client_secret": YT_CLIENT_SECRET,
            "refresh_token": YT_REFRESH_TOKEN,
            "grant_type": "refresh_token",
        }).encode("utf-8")
        req = urllib.request.Request("https://oauth2.googleapis.com/token", data=data, method="POST")
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8")).get("access_token", "")
    except Exception as e:
        print(f"[SCANNER] YT OAuth skip: {e}", flush=True)
        return ""


def _fetch_yt_api_metadata(vids, token):
    meta_map = {}
    if not token or not vids:
        return meta_map
    try:
        url = (
            "https://www.googleapis.com/youtube/v3/videos"
            f"?part=snippet,statistics,contentDetails&id={','.join(vids)}"
        )
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=20) as r:
            items = json.loads(r.read().decode("utf-8")).get("items", [])
        for it in items:
            sn = it.get("snippet") or {}
            st = it.get("statistics") or {}
            cd = it.get("contentDetails") or {}
            tags = ", ".join((sn.get("tags") or [])[:12])
            meta_map[it["id"]] = (
                f"Title: {sn.get('title', '')}\n"
                f"Channel: {sn.get('channelTitle', '')} | Views: {st.get('viewCount', '0')} | Duration: {cd.get('duration', '')}\n"
                f"Tags: {tags}\n"
                f"Description: {(sn.get('description') or '')[:1800]}"
            )
    except Exception as e:
        print(f"[SCANNER] YT API metadata skip: {e}", flush=True)
    return meta_map


def _fetch_yt_comments(vid, token):
    if not token:
        return ""
    try:
        url = (
            "https://www.googleapis.com/youtube/v3/commentThreads"
            f"?part=snippet&videoId={vid}&order=relevance&maxResults=20&textFormat=plainText"
        )
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=15) as r:
            items = json.loads(r.read().decode("utf-8")).get("items", [])
        lines = []
        for it in items:
            txt = (it.get("snippet", {}).get("topLevelComment", {}).get("snippet", {}).get("textDisplay") or "").strip()
            if txt:
                lines.append("- " + re.sub(r"\s+", " ", txt)[:180])
        return "\n".join(lines[:15])
    except Exception:
        return ""


def _fetch_transcript(video_id):
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        if hasattr(YouTubeTranscriptApi, "get_transcript"):
            segs = YouTubeTranscriptApi.get_transcript(video_id, languages=["en", "en-IN", "hi"])
            return " ".join(
                f"[{int(s.get('start', 0)//60):02d}:{int(s.get('start', 0)%60):02d}] {s.get('text', '')}"
                for s in segs[:700]
            )
        api = YouTubeTranscriptApi()
        segs = api.fetch(video_id, languages=["en", "en-IN", "hi"])
        return " ".join(
            f"[{int(getattr(s, 'start', 0)//60):02d}:{int(getattr(s, 'start', 0)%60):02d}] {getattr(s, 'text', '')}"
            for s in list(segs)[:700]
        )
    except Exception:
        return ""


def _groq_analyze(video_id, content):
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY not set in GitHub Secrets")
    sys_prompt = (
        "You are an expert Investigative Fact-Checker, Geopolitical Analyst, and YouTube Content Strategist for RakshaNet India. "
        "Scan the YouTube video details, top audience comments, and transcript (if present) for anti-India narrative, fake news, "
        "half-truths, racism, stereotypes, or selective poverty/slum bias (even if the video title sounds neutral). "
        "If the video is balanced/positive/neutral, return {\"trigger\": false}. "
        "If biased/fake, split the counter-analysis into complete Parts (Part 1, Part 2, max 3 parts; ~45-58 sec spoken each). "
        "STRICT RULE: NO INCOMPLETE TOPICS - finish each topic completely inside its part before starting the next topic in the next part. "
        "Tone: Confident, respectful, data-driven, YouTube-monetization safe (no personal attacks). "
        "Return ONLY valid JSON: {\"trigger\": true, \"parts\": [{\"part_num\": 1, \"title\": \"...\", \"duration\": \"55s\", "
        "\"topics\": \"...\", \"claim\": \"[Timestamp/Segment] ...\", \"counter\": \"...\", \"visual_cues\": \"...\", \"outro\": \"...\"}]}"
    )
    payload = {
        "model": "openai/gpt-oss-120b",
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": f"YouTube Video ID: {video_id}\n\n{content[:5800]}"},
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
    vids = _discover_youtube_ids(limit=10)
    print(f"[SCANNER] Discovered {len(vids)} candidate YouTube videos", flush=True)
    if not vids:
        return

    token = _yt_access_token()
    meta_map = _fetch_yt_api_metadata(vids, token)
    print(f"[SCANNER] Official YT API metadata fetched for {len(meta_map)}/{len(vids)} videos", flush=True)

    queued = 0
    for vid in vids:
        if queued >= 4:
            break
        meta = meta_map.get(vid, "")
        comments = _fetch_yt_comments(vid, token)
        tr = _fetch_transcript(vid)

        sections = []
        if meta:
            sections.append(meta)
        if tr:
            sections.append(f"Spoken Transcript:\n{tr[:2800]}")
        if comments:
            sections.append(f"Top Audience Comments:\n{comments}")
        content = "\n\n".join(sections).strip()
        if len(content) < 80:
            print(f"[SCANNER] Skip {vid}: insufficient data", flush=True)
            continue

        print(f"[SCANNER] Analyzing {vid} (meta={len(meta)}c, transcript={len(tr)}c, comments={len(comments)}c)", flush=True)
        try:
            res = _groq_analyze(vid, content)
        except Exception as e:
            print(f"[SCANNER] Groq error on {vid}: {e}", flush=True)
            continue

        if not res.get("trigger"):
            print(f"[SCANNER] Neutral/Balanced -> Skip: {vid}", flush=True)
            continue

        parts = (res.get("parts") or [])[:3]
        yt_url = f"https://www.youtube.com/watch?v={vid}"
        for p in parts:
            pnum = p.get("part_num", 1)
            ptitle = f"[NARRATIVE COUNTER | Part {pnum}] {str(p.get('title', 'Fact Check'))[:140]}"
            claim_note = str(p.get("claim", "")).strip()
            pfact = f"{claim_note} | Counter: {p.get('counter', '')} {p.get('outro', '')}".strip()[:900]
            try:
                _sb_req("jobs", method="POST", body={
                    "job_type": "youtube_short",
                    "payload": {"claim": ptitle, "fact": pfact, "purl": yt_url},
                    "status": "pending",
                })
                queued += 1
                print(f"[SCANNER] Queued Part {pnum} for {vid}: {ptitle[:75]}", flush=True)
            except Exception as e:
                print(f"[SCANNER] Queue insert error ({vid}): {e}", flush=True)
    print(f"[SCANNER] Done. Total counter parts queued: {queued}", flush=True)


if __name__ == "__main__":
    main()
