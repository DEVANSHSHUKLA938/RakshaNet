def _rn_prioritize_yt_jobs(rows):
    def _is_yt(r):
        pl = r.get("payload") or {}
        blob = f"{pl.get('claim','')} {pl.get('purl','')}".lower()
        return ("youtube.com" in blob) or ("youtu.be" in blob) or ("[narrative counter" in blob)
    return sorted(rows, key=lambda r: (0 if _is_yt(r) else 1, r.get("id", 0)))

import datetime
import json
import os
import re
import subprocess
import textwrap
import urllib.parse
import urllib.request
import urllib.error
from PIL import Image, ImageDraw, ImageFont

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip().split("/rest/")[0].rstrip("/")
SUPABASE_KEY = (os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_KEY", "")).strip()
YT_CLIENT_ID = os.environ.get("YT_CLIENT_ID", "").strip()
YT_CLIENT_SECRET = os.environ.get("YT_CLIENT_SECRET", "").strip()
YT_REFRESH_TOKEN = os.environ.get("YT_REFRESH_TOKEN", "").strip()


def _sb_headers(extra=None):
    h = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
    }
    if extra:
        h.update(extra)
    return h


def _sb_request(path, method="GET", body=None, extra_headers=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        f"{SUPABASE_URL}{path}",
        data=data,
        headers=_sb_headers(extra_headers),
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as he:
        err_body = he.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Supabase HTTP {he.code} on {path}: {err_body}") from he


def _today_completed_count():
    today_iso = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    q = urllib.parse.quote(f"{today_iso}T00:00:00Z", safe="")
    rows = _sb_request(
        f"/rest/v1/jobs?select=id&job_type=eq.youtube_short&status=eq.completed&updated_at=gte.{q}"
    )
    return len(rows or [])


def _claim_job():
    rows = _sb_request("/rest/v1/rpc/claim_next_job", method="POST", body={"p_job_type": "youtube_short"})
    return rows[0] if rows else None


def _mark_job(job_id, status, last_error=None):
    payload = {
        "status": status,
        "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    if last_error:
        payload["last_error"] = str(last_error)[:500]
    _sb_request(
        f"/rest/v1/jobs?id=eq.{job_id}",
        method="PATCH",
        body=payload,
        extra_headers={"Prefer": "return=minimal"},
    )


def _load_font(size):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _render_short(claim, fact, purl, out_path="/tmp/raksha_worker_short.mp4"):
    img = Image.new("RGB", (720, 1280), (15, 17, 23))
    draw = ImageDraw.Draw(img)

    verdict_upper = (fact or "").upper()
    if "FAKE" in verdict_upper:
        badge_text, badge_color = "FAKE ALERT", (220, 38, 38)
    elif "MISLEADING" in verdict_upper:
        badge_text, badge_color = "MISLEADING", (217, 119, 6)
    else:
        badge_text, badge_color = "VERIFIED", (22, 163, 74)

    font_brand = _load_font(34)
    font_badge = _load_font(30)
    font_title = _load_font(36)
    font_body = _load_font(28)
    font_footer = _load_font(22)

    draw.rectangle([0, 0, 720, 110], fill=(24, 28, 38))
    draw.text((40, 34), "RAKSHANET INDIA", font=font_brand, fill=(255, 255, 255))
    draw.rounded_rectangle([40, 145, 300, 205], radius=12, fill=badge_color)
    draw.text((60, 158), badge_text, font=font_badge, fill=(255, 255, 255))

    y = 240
    draw.text((40, y), "CLAIM:", font=font_footer, fill=(148, 163, 184))
    y += 35
    for line in textwrap.wrap(str(claim or "")[:220], width=30)[:6]:
        draw.text((40, y), line, font=font_title, fill=(255, 255, 255))
        y += 46

    y += 30
    draw.line([(40, y), (680, y)], fill=(51, 65, 85), width=2)
    y += 30
    draw.text((40, y), "VERIFIED FACT:", font=font_footer, fill=(148, 163, 184))
    y += 35
    for line in textwrap.wrap(str(fact or "")[:360], width=36)[:10]:
        draw.text((40, y), line, font=font_body, fill=(226, 232, 240))
        y += 38

    draw.rectangle([0, 1130, 720, 1280], fill=(24, 28, 38))
    draw.text((40, 1155), "Verify Free: t.me/rakshanet_devansh_bot", font=font_footer, fill=(248, 113, 113))
    draw.text((40, 1192), "Portal: devanshshukla938.github.io/RakshaNet", font=font_footer, fill=(203, 213, 225))
    draw.text((40, 1228), f"Source: {str(purl or 'Verified Feed')[:46]}", font=font_footer, fill=(148, 163, 184))

    frame_path = "/tmp/raksha_frame.png"
    img.save(frame_path)

    voice_path = "/tmp/rn_voice.mp3"
    has_voice = False
    try:
        clean_claim = re.sub(r"\[[^\]]*\]|https?://\S+", "", str(claim or "")).strip()[:160]
        clean_fact = re.sub(r"\[[^\]]*\]|https?://\S+|\(Case:[^)]*\)", "", str(fact or "")).strip()[:320]
        spoken = f"RakshaNet India Alert. Claim: {clean_claim}. Verified Fact: {clean_fact}. Stay safe and verify free on RakshaNet India."
        if os.path.exists(voice_path):
            os.remove(voice_path)
        subprocess.run(
            ["edge-tts", "--voice", "en-IN-PrabhatNeural", "--rate=-4%", "--text", spoken, "--write-media", voice_path],
            check=True, timeout=30, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        has_voice = os.path.exists(voice_path) and os.path.getsize(voice_path) > 1000
    except Exception as ve:
        print(f"[WORKER] TTS fallback to silent: {ve}", flush=True)

    if has_voice:
        cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-i", frame_path,
            "-i", voice_path,
            "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "aac", "-b:a", "128k", "-shortest",
            out_path,
        ]
    else:
        cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-i", frame_path,
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-t", "12",
            "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "aac", "-shortest",
            out_path,
        ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_path


def _upload_youtube(video_path, claim, fact, purl):
    if not (YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN):
        raise RuntimeError("Missing YouTube OAuth secrets in GitHub Actions")

    tok_payload = urllib.parse.urlencode({
        "client_id": YT_CLIENT_ID,
        "client_secret": YT_CLIENT_SECRET,
        "refresh_token": YT_REFRESH_TOKEN,
        "grant_type": "refresh_token",
    }).encode("utf-8")
    tok_req = urllib.request.Request("https://oauth2.googleapis.com/token", data=tok_payload, method="POST")
    with urllib.request.urlopen(tok_req, timeout=20) as resp:
        tok = json.loads(resp.read().decode("utf-8")).get("access_token", "")
    if not tok:
        raise RuntimeError("Failed to refresh YouTube access token")

    upper = (fact or "").upper()
    tag = "[FAKE]" if "FAKE" in upper else ("[MISLEADING]" if "MISLEADING" in upper else "[VERIFIED]")
    clean_c = re.sub(r"[<>\r\n]+", " ", str(claim or "")).strip() or "Fact Check Alert"
    yt_title = f"{tag} {clean_c[:65].strip()} #Shorts #FactCheck"[:98].strip()

    meta = {
        "snippet": {
            "title": yt_title,
            "description": (
                f"{fact}\n\nProof: {purl}\n\n"
                "Verify: https://t.me/rakshanet_devansh_bot\n"
                "Desk: https://t.me/RakshaNet_India\n"
                "Portal: https://devanshshukla938.github.io/RakshaNet/\n"
                "X: https://x.com/RakshaNetIndia\n"
                "Instagram: https://www.instagram.com/rakshanet_india/\n"
                "#Shorts #FactCheck #India"
            ),
            "categoryId": "25",
        },
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
    }

    init_req = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        data=json.dumps(meta).encode("utf-8"),
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(init_req, timeout=20) as init_resp:
        up_url = init_resp.headers.get("Location", "")
    if not up_url:
        raise RuntimeError("No resumable upload Location header returned by YouTube")

    with open(video_path, "rb") as vf:
        video_bytes = vf.read()
    up_req = urllib.request.Request(
        up_url,
        data=video_bytes,
        headers={"Content-Type": "video/mp4"},
        method="PUT",
    )
    with urllib.request.urlopen(up_req, timeout=90) as up_resp:
        res = json.loads(up_resp.read().decode("utf-8"))
        return res.get("id", "")


def main():
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise SystemExit("SUPABASE_URL or SUPABASE_KEY not set")

    done_today = _today_completed_count()
    print(f"[WORKER] Completed YT jobs today: {done_today}/5", flush=True)
    if done_today >= 5:
        print("[WORKER] Daily cap reached, exiting cleanly.", flush=True)
        return

    processed = 0
    while processed < 2 and (done_today + processed) < 5:
        job = _claim_job()
        if not job:
            print("[WORKER] No pending youtube_short jobs.", flush=True)
            break
        job_id = job["id"]
        payload = job.get("payload") or {}
        try:
            vid_path = _render_short(
                payload.get("claim", ""),
                payload.get("fact", ""),
                payload.get("purl", ""),
            )
            yt_id = _upload_youtube(
                vid_path,
                payload.get("claim", ""),
                payload.get("fact", ""),
                payload.get("purl", ""),
            )
            _mark_job(job_id, "completed")
            print(f"[WORKER] Job {job_id} completed -> https://youtube.com/shorts/{yt_id}", flush=True)
            processed += 1
        except urllib.error.HTTPError as he:
            err_body = ""
            try: err_body = he.read().decode("utf-8", "ignore")[:500]
            except Exception: pass
            msg = f"HTTP {he.code} {he.reason}: {err_body}"
            _mark_job(job_id, "failed", msg)
            print(f"[WORKER] Job {job_id} failed: {msg}", flush=True)
        except Exception as exc:
            _mark_job(job_id, "failed", str(exc))
            print(f"[WORKER] Job {job_id} failed: {exc}", flush=True)
            break


if __name__ == "__main__":
    main()
