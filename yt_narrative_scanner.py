import json, os, re, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone

_raw_sb = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_URL = re.sub(r"/rest/v1/?$", "", _raw_sb)
SUPABASE_KEY = (os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_KEY", "")).strip()
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()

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


def _walk_video_renderers(obj, out):
    if isinstance(obj, dict):
        if "videoRenderer" in obj and isinstance(obj["videoRenderer"], dict):
            out.append(obj["videoRenderer"])
        for v in obj.values():
            _walk_video_renderers(v, out)
    elif isinstance(obj, list):
        for item in obj:
            _walk_video_renderers(item, out)


def _discover_youtube_videos(limit=10):
    seen, found = set(), []
    already = _existing_urls()
    for q in _active_queries():
        url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(q)
        try:
            req = urllib.request.Request(url, headers=YT_HEADERS)
            html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
            m = re.search(r"var ytInitialData = (\{.*?\});\s*</script>", html, re.S)
            if not m:
                continue
            data = json.loads(m.group(1))
            vrs = []
            _walk_video_renderers(data, vrs)
            added_for_q = 0
            for vr in vrs:
                vid = vr.get("videoId", "")
                if not re.match(r"^[A-Za-z0-9_-]{11}$", vid):
                    continue
                yt_url = f"https://www.youtube.com/watch?v={vid}"
                if vid in seen or yt_url in already:
                    continue
                title = "".join(r.get("text", "") for r in (vr.get("title") or {}).get("runs", [])).strip()
                owner_runs = (vr.get("ownerText") or {}).get("runs", [])
                channel = "".join(r.get("text", "") for r in owner_runs).strip()
                channel_id = ""
                if owner_runs:
                    channel_id = (
                        owner_runs[0].get("navigationEndpoint", {})
                        .get("browseEndpoint", {})
                        .get("browseId", "")
                    )
                snippets = []
                for sn in vr.get("detailedMetadataSnippets") or []:
                    st = "".join(r.get("text", "") for r in (sn.get("snippetText") or {}).get("runs", []))
                    if st:
                        snippets.append(st.strip())
                views = (vr.get("viewCountText") or {}).get("simpleText", "")
                published = (vr.get("publishedTimeText") or {}).get("simpleText", "")
                duration = (vr.get("lengthText") or {}).get("simpleText", "")
                seen.add(vid)
                found.append({
                    "vid": vid,
                    "title": title,
                    "channel": channel,
                    "channel_id": channel_id,
                    "snippet": " ".join(snippets),
                    "views": views,
                    "published": published,
                    "duration": duration,
                    "query": q,
                })
                added_for_q += 1
                if len(found) >= limit:
                    return found
                if added_for_q >= 2:
                    break
        except Exception as e:
            print(f"[SCANNER] Search skip ({q}): {e}", flush=True)
    return found


def _fetch_channel_feed_desc(channel_id, vid):
    if not channel_id:
        return ""
    try:
        req = urllib.request.Request(
            f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}",
            headers={"User-Agent": "RakshaNet-Scanner/2.0"},
        )
        xml = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "ignore")
        entries = re.findall(r"<entry>(.*?)</entry>", xml, re.S)
        for ent in entries:
            if f"<yt:videoId>{vid}</yt:videoId>" in ent:
                dm = re.search(r"<media:description>(.*?)</media:description>", ent, re.S)
                if dm:
                    return dm.group(1).strip()[:2000]
    except Exception:
        pass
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
        "Scan the YouTube video title, channel, description, search snippet, and spoken transcript (if present) for anti-India narrative, "
        "fake news, half-truths, racism, stereotypes, or selective poverty/slum bias (even if the video title sounds neutral). "
        "If the video is balanced/positive/neutral/unrelated, return {\"trigger\": false}. "
        "If biased/fake/anti-India, split the counter-analysis into complete Parts (Part 1, Part 2, max 3 parts; ~45-58 sec spoken each). "
        "STRICT RULE: NO INCOMPLETE TOPICS - finish each topic completely inside its part before starting the next topic in the next part. "
        "Tone: Confident, respectful, data-driven, YouTube-monetization safe (no personal attacks). "
        "Return ONLY valid JSON: {\"trigger\": true, \"parts\": [{\"part_num\": 1, \"title\": \"...\", \"duration\": \"55s\", "
        "\"topics\": \"...\", \"claim\": \"[Timestamp/Segment] ...\", \"counter\": \"...\", \"visual_cues\": \"...\", \"outro\": \"...\"}]}"
    )
    payload = {
        "model": "openai/gpt-oss-120b",
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": f"YouTube Video ID: {video_id}\n\n{content[:3000]}"},
        ],
        "temperature": 0.2,
    }
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json", "User-Agent": "curl/8.5.0"},
        method="POST",
    )
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                txt = json.loads(r.read().decode("utf-8"))["choices"][0]["message"]["content"]
            break
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt == 0:
                print(f"[SCANNER] Groq 429 on {video_id}, waiting 15s...", flush=True)
                time.sleep(15)
                continue
            raise
    m = re.search(r"\{.*\}", txt, re.S)
    return json.loads(m.group(0)) if m else {"trigger": False}


def main():
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise SystemExit("SUPABASE_URL or SUPABASE_KEY missing")
    videos = _discover_youtube_videos(limit=10)
    print(f"[SCANNER] Discovered {len(videos)} candidate YouTube videos", flush=True)
    if not videos:
        return

    queued = 0
    for v in videos:
        if queued >= 4:
            break
        vid = v["vid"]
        full_desc = _fetch_channel_feed_desc(v["channel_id"], vid)
        tr = _fetch_transcript(vid)

        sections = [
            f"Search Topic: {v['query']}",
            f"Title: {v['title']}",
            f"Channel: {v['channel']} | Views: {v['views']} | Duration: {v['duration']} | Published: {v['published']}",
        ]
        if v["snippet"]:
            sections.append(f"Search Snippet: {v['snippet']}")
        if full_desc:
            sections.append(f"Full Video Description:\n{full_desc}")
        if tr:
            sections.append(f"Spoken Transcript:\n{tr[:2800]}")
        content = "\n\n".join(sections).strip()

        print(
            f"[SCANNER] Analyzing {vid} | {v['title'][:55]} (desc={len(full_desc)}c, tr={len(tr)}c)",
            flush=True,
        )
        time.sleep(8)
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
