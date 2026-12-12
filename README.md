# RakshaNet India — 24x7 Autonomous Cyber-Fraud, Forensics & Fact-Check Shield

Built solo by Devansh Shukla | 100% ₹0 Citizen-Free Public Shield | National Cyber Helpline: 1930

## Live Architecture (₹0 Cloud Stack)
- Editorial Web Portal & Android PWA: https://devanshshukla938.github.io/RakshaNet/ (docs/)
- Edge Gateway & Threat-Intel API: Cloudflare Workers (cloudflare_worker.js — /api/cases, /api/ledger, /api/blocklist, /v1/check rate-limited at 30 req/min/IP)
- Core Bot & API Origin: Render Free Tier (main.py) + UptimeRobot 24x7 anti-sleep monitor
- Persistent Cloud Database & Queue: Supabase PostgreSQL (ledger, jobs, campaign_log, audit_logs with Row-Level Security)
- Heavy Media & Radar Workers (7 GB RAM): GitHub Actions (video_worker.yml, autopilot.yml, keepalive.yml)
- Browser Protection: Chrome/Edge MV3 Auto-Block Extension (extension/)

## Modular Codebase
- main.py — Telegram bot handlers, HTTP API endpoints, Phase 3/4 multi-platform broadcast
- cyber_shield.py — 3-Layer Phishing URL & Zero-Execution .apk Trojan Scanner, crt.sh Pre-Attack CT Radar, 0-100 Risk Gate, SHA-256 Evidence Vault, Takedown Packet, CERT-In + NCIIPC Feeds
- warfare_shield.py — Universal Narrative Radar (GDELT, Reddit, PIB/Defence RSS), Multi-Minute Video Keyframe & Audio Forensics, EXIF AI-Tag Forensics, TF-IDF Bot-Cluster Detector, Official RBI/NPCI/IMF/ISRO Stats Vault, EN/HI Counter-Kit
- citizen_shield.py — SMB Website Hygiene Checker (SSL/SPF/DMARC/DPDP), Hindi Neural Voice-Notes, Digital Arrest Panic Mode & Family Card
- enterprise_shield.py — HMAC-SHA256 Signed Webhooks, Audit Logs, B2B Brand Impersonation Shield, Monthly Cyber-Fraud Telemetry Report
- video_worker.py & cloud_sync.py — Offloaded 720p Short-Video Renderer & 30-min Autonomous Sync

## Telegram Commands (@rakshanet_devansh_bot)
- /verify or send any text/URL/photo/video/audio/.apk
- /ctradar — Pre-Attack crt.sh Lookalike SSL Radar
- /guard — Telegram Group Auto-Guard Setup
- /takedown <url> — 1-Click 1930 / I4C / CERT-In / IT Rules 2021 Packet
- /certin — Live CERT-In + NCIIPC Sector Advisories
- /warfare [video_url] — Narrative Radar & Video Forensics
- /counter <claim> — EN/HI Counter-Kit & X Community Note
- /hygiene <domain> — SMB SSL/SPF/DMARC/DPDP Audit
- /panic | /voice <text> | /dns — Digital Arrest Shield, Hindi Voice & 1-Min Private DNS
- /brand <name> [domain] | /report — B2B Brand Shield & Monthly Telemetry Report

## Running Unit Tests
    ./venv/bin/python3 -m unittest discover -s tests -v
