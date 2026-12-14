import ast, re, sys

with open("main.py", "r", encoding="utf-8") as f:
    src = f.read()

def replace_func(source, sig_start, next_sig, new_body):
    i1 = source.find(sig_start)
    assert i1 != -1, f"Missing: {sig_start}"
    i2 = source.find(next_sig, i1 + len(sig_start))
    assert i2 != -1, f"Missing next: {next_sig}"
    return source[:i1] + new_body.rstrip() + "\n\n" + source[i2:]

new_get_speech = """def get_speech(vid_path):
    import os, subprocess, requests, tempfile, shutil
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not groq_key or not os.path.exists(vid_path):
        return ""
    tmpdir = tempfile.mkdtemp(prefix="rk_sp_")
    try:
        r_ff = subprocess.run(
            ["ffmpeg", "-y", "-i", vid_path, "-vn", "-f", "segment", "-segment_time", "600",
             "-c:a", "libmp3lame", "-b:a", "48k", os.path.join(tmpdir, "chk_%03d.mp3")],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        if r_ff.returncode != 0:
            return ""
        files = sorted(os.path.join(tmpdir, f) for f in os.listdir(tmpdir) if f.startswith("chk_") and f.endswith(".mp3"))
        parts = []
        for idx, fp in enumerate(files):
            try:
                with open(fp, "rb") as af:
                    resp = requests.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={"Authorization": f"Bearer {groq_key}"},
                        files={"file": (os.path.basename(fp), af, "audio/mpeg")},
                        data={"model": "whisper-large-v3"},
                        timeout=45,
                    )
                if resp.status_code == 200:
                    txt = resp.json().get("text", "").strip()
                    if txt:
                        parts.append(f"[~{idx*10:02d}:00] {txt}" if len(files) > 1 else txt)
            except Exception:
                pass
        return " ".join(parts).strip()
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
"""

new_analyze_video = """def analyze_video(url):
    import urllib.parse, tempfile, shutil, requests
    tmpdir = tempfile.mkdtemp(prefix="rk_av_")
    vid = os.path.join(tmpdir, "main_vid.mp4")
    aud = os.path.join(tmpdir, "full_aud.mp3")
    title = url
    try:
        try:
            oe = requests.get(f"https://www.youtube.com/oembed?url={urllib.parse.quote(url)}&format=json", timeout=6).json()
            title = oe.get("title", url)
        except Exception:
            pass
        aud_ok = subprocess.run(["yt-dlp", "-x", "--audio-format", "mp3", "--audio-quality", "9", "-o", aud, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
        vid_ok = subprocess.run(["yt-dlp", "-f", "worst[ext=mp4]/worst", "-o", vid, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
        if not aud_ok and not vid_ok:
            return 25, "CLOUD CHECK", title, ["Cloud video download restricted; title verified"]
        speech = get_speech(aud if aud_ok else vid)
        claim_txt = extract_video_claim(vid if (vid_ok and os.path.exists(vid)) else "", speech)
        b_vals, blur_flags, recycled = [], 0, False
        seen_hashes = set()
        if vid_ok and os.path.exists(vid):
            try:
                import imagehash
                cap = cv2.VideoCapture(vid)
                total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
                conn = sqlite3.connect(DB_FILE)
                conn.execute("CREATE TABLE IF NOT EXISTS video_hashes (phash TEXT UNIQUE, label TEXT)")
                for idx in range(0, total, max(1, total // 10)):
                    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                    ret, frame = cap.read()
                    if not ret:
                        continue
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    ph = str(imagehash.phash(Image.fromarray(gray)))
                    if ph in seen_hashes:
                        continue
                    seen_hashes.add(ph)
                    if conn.execute("SELECT 1 FROM video_hashes WHERE phash=?", (ph,)).fetchone():
                        recycled = True
                    else:
                        conn.execute("INSERT OR IGNORE INTO video_hashes (phash, label) VALUES (?, ?)", (ph, title[:80]))
                    b_vals.append(float(np.mean(gray)))
                    h, w = gray.shape
                    fv = cv2.Laplacian(gray, cv2.CV_64F).var()
                    if fv > 0 and cv2.Laplacian(gray[h//4:3*h//4, w//4:3*w//4], cv2.CV_64F).var() < fv * 0.25:
                        blur_flags += 1
                conn.commit()
                conn.close()
                cap.release()
            except Exception:
                pass
        score, reasons = 0, []
        if recycled:
            score += 40
            reasons.append("Recycled old clip matched in pHash memory")
        if blur_flags >= 2:
            score += 25
            reasons.append("Center subject smoother than background")
        if len(b_vals) >= 2 and np.std(b_vals) > 35:
            score += 25
            reasons.append("Scene lighting jump detected")
        usable_claim = claim_txt if (claim_txt and "[NO FACTUAL CLAIM]" not in claim_txt) else ""
        q_txt = usable_claim if usable_claim else (speech if len(speech.split()) >= 4 else title)
        fc = feedparser.parse(f"https://news.google.com/rss/search?q={urllib.parse.quote(chr(32).join(q_txt.split()[:10]))}+fact+check&hl=en-IN&gl=IN&ceid=IN:en")
        if fc.entries:
            score += 30
            reasons.append(f"Ref: {fc.entries[0].title[:65]}")
        verdict = "AUTO-COUNTER (HIGH RISK)" if score >= 85 else ("NEEDS REVIEW" if score >= 50 else "LIKELY SAFE")
        out_txt = usable_claim[:220] if usable_claim else (speech[:200] if speech else title[:120])
        return score, verdict, out_txt, reasons
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
"""

new_extract = """def extract_video_claim(vid_path, speech_text=""):
    import os, base64, requests, subprocess, tempfile, shut