# RakshaNet India 3.0 — Sub-Millisecond Indian Cyber-Fraud & Threat Defense Engine

Built and maintained solo by **Devansh Shukla**.

RakshaNet is a production-hardened, zero-cost-infrastructure cyber defense platform tailored for Indian fraud vectors (**Digital Arrest**, **UPI Collect/QR traps**, **RTO/Wedding .apk malware**, **Telegram prepaid job scams**, **loan-app sextortion**, and **Bank/Utility KYC phishing**), paired with passive OWASP security auditing, deepfake media checks, a WhatsApp Cloud API bot, and a 6-hour automated threat blocklist pipeline.

- **Live Web Hub:** https://devanshshukla938.github.io/RakshaNet/
- **Edge WAF Gateway:** https://rakshanet-edge.devanshshukla938.workers.dev
- **Origin API (FastAPI):** https://rakshanet-8ldu.onrender.com

---

## Verified Benchmark Results (500-Message Brutal Evaluation)

Rather than claiming unverified accuracy, RakshaNet is benchmarked against `benchmarks/eval_dataset.jsonl` — **500 unique Indian messages** (250 scams across 10 attack vectors including obfuscated evasion like `K.Y.C` / `D1g1tal Arr3st`, and 250 safe messages including genuine Bank OTPs, UPI alerts, and RBI/Police/Bank cyber-awareness advisories as hard negatives).

| Metric | Baseline Engine | Upgraded Engine | Target Gate |
|---|---:|---:|---:|
| **Recall (`risk_score >= 40`)** | 32.40% (81/250) | **100.00% (250/250)** | `>= 95.0%` |
| **Precision (`risk_score >= 40`)** | 83.51% | **100.00% (0 FP)** | `>= 95.0%` |
| **False-Positive Rate (FPR)** | 6.40% (16/250) | **0.00% (0/250)** | `<= 0.5%` |
| **F1 Score (`>= 40`)** | 46.69% | **100.00%** | — |
| **p50 / p95 Latency** | 0.090 / 0.121 ms | **0.156 / 0.239 ms** | `< 2.0 ms` |
| **Sustained 1-Core Throughput** | 8,242 req/s | **4,432.6 req/s** | `> 1,000 req/s` |
| **8-Thread Concurrent Throughput** | 11,064 req/s | **6,029.2 req/s** | `1000/1000 OK` |
| **Peak Traced Memory (2,000 reqs)** | 0.01 MB | **0.01 MB** | Zero leak |
| **Adversarial ReDoS (10KB payload)** | 4.796 ms | **12.971 ms max** | `< 50 ms` |

Full per-category breakdown and misclassified edge cases are published in [`benchmarks/BENCHMARK_REPORT.md`](benchmarks/BENCHMARK_REPORT.md).

---

## System Architecture

```mermaid
flowchart LR
    U["Citizen / WhatsApp / B2B Client"] --> CF["Cloudflare Edge WAF (Rate Limit & Bot Filter)"]
    U --> GH["GitHub Pages Static Hub (docs/index.html + jsQR)"]
    GH -->|"On-device QR Decode"| GH
    GH -->|"GET /v1/check & POST /v1/*"| CF
    CF --> API["Render FastAPI Origin (512MB RAM)"]
    WA["Meta WhatsApp Cloud API (v21.0)"] -->|"HMAC-SHA256 Webhook"| API
    API --> S1["scam_shield.py (<0.3ms p95)"]
    API --> S2["deepfake_shield.py (Audio/Voice/Video)"]
    API --> S3["owasp_lite_scanner.py (Passive Header/TLS Audit)"]
    API --> S4["pii_hygiene.py (DPDP Act Redaction)"]
    API --> S5["evidence_packet.py (1930 Cybercrime Kit)"]
    GHA["GitHub Actions (6h Threat Sync + 14m Keep-Alive)"] -->|"blocklist.json / dns_blocklist.txt"| GH
    GHA -->|"GET /health"| API
```

---

## Key Engineering Decisions & Trade-Offs

1. **Deterministic Sub-Millisecond Hot Path (512MB RAM Constraint):**
   Running local transformer/LLM inference on a 512MB free-tier container causes OOM kills and 2–5s latency spikes. `scam_shield.py` pre-compiles weighted Bharat-first regex signatures at import time, runs an adversarial evasion normalizer (`K.Y.C` -> `KYC`, `D1g1tal` -> `Digital`, zero-width stripping), and applies context-aware damping for genuine Bank OTPs and official RBI/Police advisories — achieving **100.00% recall** and **0.00% FPR** in **0.239 ms p95**.
2. **Privacy-First On-Device QR Inspection:**
   In `docs/shield_ui.js`, UPI QR screenshots are decoded locally in the browser using `jsQR` (with Safari-safe canvas scaling) so sensitive payment screenshots never leave the user's device; only extracted `upi://pay` parameters are audited.
3. **DPDP Act PII Redaction & Security Hardening:**
   - Automatic masking of Aadhaar, PAN, and sensitive identifiers via `pii_hygiene.py`.
   - Strict `createElement` + `textContent` DOM rendering in `docs/index.html` (zero `innerHTML` sinks).
   - SSRF URL validation, prompt-injection sanitization, API rate limiting, HMAC webhook signature checks, and security headers verified by `tests/test_rakshanet_v2.py`.
4. **Cold-Start Mitigation on Free-Tier Hosting:**
   `.github/workflows/keep_alive.yml` pings `/health` every 14 minutes so live demos and WhatsApp webhook responses remain warm.

---

## Core Modules

- `scam_shield.py` — Bharat-first scam classifier, adversarial normalizer, IOC extractor (UPI IDs, phone numbers, URLs, INR amounts), and 1930/Chakshu alert formatter.
- `api_v1_routes.py` & `main.py` — FastAPI server handling `/v1/check`, `/v1/citizen/*`, `/v1/b2b/*`, and Meta WhatsApp Cloud API (`v21.0`) text + voice/audio/video deepfake checks.
- `deepfake_shield.py` — Media forensics check wired into `/v1/citizen/deepfake-check` and WhatsApp incoming media.
- `owasp_lite_scanner.py` — Passive security header, TLS, and misconfiguration scanner for web endpoints.
- `ocs/` — static GitHub Pages defense hub, 4-tab Shield UI (`Scam Check`, `UPI QR Check`, `OWASP Audit`, `1930 Evidence Kit`), Public Audit Ledger, and open threat feeds (`blocklist.json`, `dns_blocklist.txt`).
- `benchmarks/` — Reproducible 500-message dataset generator, accuracy/capacity/ReDoS runner, and generated report card.

---

## Reproduce Locallly (Tests & Benchmark)

```bash
git clone https://github.com/DEVANSHSHUKLA938/RakshaNet.git
cd RakshaNet
python3 -m venv venv
./venv/bin/pip install -r requirements.txt

# Run all 36 unit, OWASP security, and accuracy/latency regression tests
./venv/bin/python3 -m unittest discover -s tests -v

# Run full 500-message accuracy + 2,000-req capacity + ReDoS stress benchmark
./venv/bin/python3 benchmarks/run_benchmark.py
```

## Full-Project Multi-Language & Capacity Audit

- **13-Language Detection & Scam Rules:** `en, hi, hinglish, bn, mr, ta, te, gu, pa, kn, ml, or, ur` (**19/19 PASS**)
- **Module Hardening Audit:** QR Shield (`5/5`), APK Scanner (`5/5`), Deepfake Shield (`4/4`), OWASP SSRF (`9/9`), DPDP PII (`6/6` incl. UPI), WAF (`3/3`), Evidence Vault (`2/2`)
- **Measured Process Footprint:** `16.9 MB` Max RSS (`3.3%` of 512 MB Render Free Tier)
- **Full Concurrency & User Capacity Breakdown:** See [benchmarks/FULL_CAPACITY_REPORT.md](benchmarks/FULL_CAPACITY_REPORT.md)
