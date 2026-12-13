import json
import os
import re
import socket
import ssl
import urllib.parse
import urllib.request
from datetime import datetime, timezone


def _doh_txt(name: str) -> list:
    try:
        u = f"https://cloudflare-dns.com/dns-query?name={urllib.parse.quote(name)}&type=TXT"
        req = urllib.request.Request(u, headers={"Accept": "application/dns-json", "User-Agent": "RakshaNet/1.0"})
        with urllib.request.urlopen(req, timeout=5) as r:
            data = json.loads(r.read().decode("utf-8", "ignore"))
        return [str(a.get("data", "")).strip('"') for a in data.get("Answer", [])]
    except Exception:
        return []


def _ssl_days_left(dom: str):
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((dom, 443), timeout=5) as sock:
            with ctx.wrap_socket(sock, server_hostname=dom) as ssock:
                cert = ssock.getpeercert()
        na = cert.get("notAfter")
        if na:
            dt = datetime.strptime(na, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
            return (dt - datetime.now(timezone.utc)).days
    except Exception:
        return None
    return None


def audit_smb_website(domain_or_url: str) -> dict:
    from cyber_shield import is_safe_public_host as _is_pub
    if not _is_pub(domain_or_url):
        return {"domain": domain_or_url, "score": 0, "grade": "BLOCKED", "issues": ["Private/internal host blocked (SSRF protection)"]}
    dom = (domain_or_url or "").strip().lower().replace("https://", "").replace("http://", "").split("/")[0].split(":")[0]
    if not dom or "." not in dom:
        return {"error": "Invalid domain"}

    score = 0
    checks = []
    fixes = []

    # 1) SSL Check (25 pts)
    ssl_days = _ssl_days_left(dom)
    if ssl_days is not None and ssl_days > 0:
        score += 25
        checks.append(f"SSL: Valid ({ssl_days} days remaining)")
    else:
        checks.append("SSL: Missing or Invalid HTTPS")
        fixes.append("Enable free HTTPS/SSL via Cloudflare or Let's Encrypt.")

    # 2) SPF Check (25 pts)
    txt_root = _doh_txt(dom)
    has_spf = any("v=spf1" in t.lower() for t in txt_root)
    if has_spf:
        score += 25
        checks.append("SPF: Configured (protects against basic email spoofing)")
    else:
        checks.append("SPF: Missing")
        fixes.append("Add a TXT record 'v=spf1 include:_spf.google.com ~all' (or your mail provider) to stop scammers spoofing your domain email.")

    # 3) DMARC Check (25 pts)
    txt_dmarc = _doh_txt(f"_dmarc.{dom}")
    has_dmarc = any("v=dmarc1" in t.lower() for t in txt_dmarc)
    if has_dmarc:
        score += 25
        checks.append("DMARC: Configured")
    else:
        checks.append("DMARC: Missing")
        fixes.append("Add '_dmarc' TXT record: 'v=DMARC1; p=quarantine; rua=mailto:security@" + dom + "'.")

    # 4) DPDP Act 2023 / Privacy & Grievance Check (25 pts)
    has_dpdp = False
    try:
        req = urllib.request.Request(f"https://{dom}/", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=6) as r:
            html = r.read(250000).decode("utf-8", "ignore").lower()
        if any(k in html for k in ("privacy policy", "dpdp", "data protection", "grievance", "terms")):
            has_dpdp = True
    except Exception:
        pass
    if has_dpdp:
        score += 25
        checks.append("DPDP / Privacy Notice: Detected on homepage")
    else:
        checks.append("DPDP / Privacy Notice: Not detected on homepage")
        fixes.append("Publish a clear Privacy Policy & Grievance Officer contact under India DPDP Act 2023.")

    grade = "A" if score >= 85 else ("B" if score >= 65 else ("C" if score >= 45 else "D"))
    return {"domain": dom, "score": score, "grade": grade, "checks": checks, "fixes": fixes}


async def generate_hindi_voice_note(text: str, out_path: str) -> bool:
    try:
        import edge_tts
        clean = re.sub(r"https?://\S+", "", text or "").strip()[:700]
        if not clean:
            return False
        comm = edge_tts.Communicate(clean, "hi-IN-SwaraNeural")
        await comm.save(out_path)
        return os.path.exists(out_path) and os.path.getsize(out_path) > 500
    except Exception:
        return False


def make_family_panic_card(out_path: str) -> str:
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (1080, 1080), "#FFFFFF")
    draw = ImageDraw.Draw(img)

    def _f(sz):
        for p in ("fonts/NotoSans-Bold.ttf", "fonts/Inter-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/System/Library/Fonts/Helvetica.ttc"):
            if os.path.exists(p):
                try:
                    return ImageFont.truetype(p, sz)
                except Exception:
                    pass
        return ImageFont.load_default()

    f_hdr, f_title, f_item, f_foot = _f(36), _f(54), _f(38), _f(30)
    draw.rectangle([0, 0, 1080, 22], fill="#991B1B")
    draw.text((70, 62), "RAKSHANET INDIA  •  FAMILY CYBER SAFETY CARD", fill="#991B1B", font=f_hdr)
    draw.text((70, 132), "DIGITAL ARREST IS 100% FAKE!", fill="#0F172A", font=f_title)

    rules = [
        ("1. HANG UP IMMEDIATELY", "Indian Police, CBI, ED, RBI or Courts NEVER conduct 'Digital Arrest' on WhatsApp or Video Call.", "#FEE2E2", "#991B1B"),
        ("2. ZERO MONEY TRANSFER", "No government officer ever asks for money/UPI/RTGS to 'verify' your bank account.", "#FEF3C7", "#92400E"),
        ("3. DIAL 1930 & BLOCK", "Call Cyber Helpline 1930 or report at cybercrime.gov.in & Sanchar Saathi (Chakshu).", "#DCFCE7", "#166534"),
    ]
    y = 245
    for title, desc, bg, fg in rules:
        draw.rounded_rectangle([68, y, 1012, y + 195], radius=18, fill=bg)
        draw.text((98, y + 24), title, fill=fg, font=f_item)
        # wrap desc manually
        words, lines, cur = desc.split(), [], ""
        for w in words:
            if len(cur + " " + w) <= 44:
                cur = (cur + " " + w).strip()
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        dy = y + 84
        for ln in lines[:2]:
            draw.text((98, dy), ln, fill="#0F172A", font=f_foot)
            dy += 42
        y += 225

    draw.rectangle([70, 940, 1010, 944], fill="#E2E8F0")
    draw.text((70, 974), "Share this card with Parents & Family  |  RakshaNet by Devansh Shukla", fill="#475569", font=f_foot)
    img.save(out_path, format="PNG")
    return out_path
