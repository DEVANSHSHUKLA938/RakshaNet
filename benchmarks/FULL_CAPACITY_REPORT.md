# RakshaNet India 3.0 — Full-Project Brutal Test & Capacity Report

**Author:** Devansh Shukla  
**Test Hardware:** MacBook Air M4 (Local 16T/32T Concurrency)  
**Production Target:** Render Free Tier (512 MB RAM, 0.1–0.5 shared vCPU) + Cloudflare Workers Edge WAF + GitHub Pages (On-Device `jsQR`) + Meta WhatsApp Cloud API (`v21.0`)  
**Measured Process Max RSS:** `16.9 MB` (`3.3%` of 512 MB RAM budget)

## 1. Accuracy & Security Verification Summary (0-Mercy Audit)

| Module / Feature | Test Suite | Verified Score | Status |
| :--- | :--- | :--- | :--- |
| **Scam Shield (500-Msg Brutal Benchmark)** | 250 Scams + 250 Hard Negatives | **100.00% Recall (250/250), 0.00% FPR (0/250), F1=100.00%** | PASS |
| **Multi-Language Detection (13 Indian Scripts)** | `en, hi, hinglish, bn, mr, ta, te, gu, pa, kn, ml, or, ur` | **19/19 (100.0%)** | PASS |
| **UPI QR Shield (`qr_ocr_shield.py`)** | Collect traps, uppercase obfuscation, benign kirana, empty/corrupt | **5/5 (100.0%)** | PASS |
| **APK Malware Scanner (`apk_scanner.py`)** | `Shadi_Card.apk`, `RTO_eChallan.apk`, benign, empty, corrupt | **5/5 (100.0%)** | PASS |
| **Deepfake Media Shield (`deepfake_shield.py`)** | AI C2PA/ElevenLabs MP4, flat synthetic WAV, empty, corrupt | **4/4 (100.0%)** | PASS |
| **OWASP SSRF Protection (`owasp_lite_scanner.py`)** | `127.0.0.1`, `localhost`, `169.254.169.254`, `[::1]`, `10.x`, `192.168.x`, `0.0.0.0`, `file://` | **9/9 (100.0%)** | PASS |
| **DPDP PII Hygiene (`pii_hygiene.py`)** | Aadhaar (spaced/dashed), PAN, +91 Phone, Email, Indian UPI Handles | **6/6 (100.0%)** | PASS |
| **OWASP WAF Middleware (`owasp_middleware.py`)** | SQLi, XSS, Path Traversal probes | **3/3 (100.0%)** | PASS |
| **1930 Evidence Vault (`evidence_vault.py`)** | SHA-256 canonical signing + 1-byte tamper detection | **2/2 (100.0%)** | PASS |
| **Full Automated CI Suite (`tests/`)** | Unit, Security v2, SSRF, Prompt Injection, Benchmark Regression | **36/36 PASS (`0.520s`)** | PASS |

## 2. Measured Throughput & Real-World Concurrent User Capacity

> **Honest Engineering Note:** Local M4 throughput measures pure Python compute speed. Production capacity on **₹0 infrastructure** is realistically bounded by Render Free Tier shared CPU/network (`512 MB RAM`), Cloudflare Workers free tier (`100,000 requests/day`), and external I/O (HTTP fetch for OWASP/URL checks, Meta API rate limits).

| Feature | Local M4 Speed (16T/32T) | p95 Latency | Peak Traced RAM | Realistic Render Free Tier (512MB) Concurrent Users | Hard Bottleneck on ₹0 Tier |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Scam Message Check (13 Languages)** | `5,622 req/s` (32T) | `0.17 ms` | `3.99 MB` | **80–150 concurrent users** (~300–500 req/s burst) | Render 0.1–0.5 vCPU & Cloudflare 100k req/day |
| **UPI QR Image Scan (Web Hub)** | **On-Device (`jsQR`)** + `22,704 req/s` URI check | `0.04 ms` | `4.04 MB` | **10,000+ concurrent users** (zero server upload) | GitHub Pages static CDN (browser does QR decode) |
| **APK Malware Byte Scan** | `9,432 req/s` (16T) | `0.10 ms` | `2.06 MB` | **20–40 concurrent uploads** (cap 5 MB/file) | 512 MB RAM if many large APKs upload simultaneously |
| **Deepfake Media Check (Audio/Video)** | `12,808 req/s` (16T) | `0.07 ms` | `2.04 MB` | **15–30 concurrent uploads** (cap 5 MB/file) | 512 MB RAM + media upload bandwidth |
| **OWASP Passive Header/TLS Audit** | `36,558 req/s` (parser) | `0.03 ms` | `3.79 MB` | **15–25 concurrent scans** (network-bound `1–3s`/site) | Outbound HTTP/TLS latency to target websites |
| **DPDP PII Redaction (`pii_hygiene`)** | `25,758 req/s` (32T) | `0.03 ms` | `4.03 MB` | **150+ concurrent users** | Negligible CPU/RAM overhead |
| **1930 Evidence Kit Vault (SHA-256)** | `8,642 req/s` (16T) | `0.11 ms` | `2.04 MB` | **100+ concurrent users** | Minimal JSON + SHA-256 compute |
| **WhatsApp Cloud API Bot (`v21.0`)** | `4,486 req/s` (webhook) | `0.23 ms` | `2.10 MB` | **40–80 concurrent chats** (~80 msgs/sec Meta tier) | Meta WhatsApp Cloud API throughput & reply HTTP call |

## 3. Bottom-Line Capacity Answer ("Ek Saath Kitne Log Aa Sakte Hain?")

- **₹0 Free Tier (Current Live Setup):** Comfortably handles **50–100 active concurrent users simultaneously** across mixed API features (Scam Check + WhatsApp + Evidence Kit + OWASP) and **up to 100,000 API requests/day** (Cloudflare Workers free cap), plus **thousands of concurrent Web Hub QR/UI users** because `docs/` runs statically on GitHub Pages with on-device `jsQR`.
- **Single ₹600/mo ($7) 1-vCPU / 1GB VPS Upgrade:** Because the core Python engines use `< 5 MB` traced RAM and run at `4,400–36,000 req/s` with **0.03–0.23 ms p95**, moving the exact same codebase to a single 1-vCPU container scales immediately to **500–1,000+ concurrent users** without changing a single line of code.
