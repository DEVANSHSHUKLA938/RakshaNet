# RakshaNet Scam Shield — Brutal Evaluation & Capacity Report

- **Dataset:** `eval_dataset.jsonl` (500 unique Indian messages: 250 Scams + 250 Safe/Hard-Negatives)
- **Latency:** p50 = `0.156 ms` | p95 = `0.239 ms` | p99 = `0.302 ms` | max = `0.335 ms`
- **Sustained Throughput (1-Core):** `4432.6 req/s` (2,000 reqs in `0.45s`, Peak Traced RAM `0.01 MB`)
- **Concurrent Throughput (8 Workers):** `6029.2 req/s` (`1000/1000` OK in `0.17s`)

## Accuracy Summary

| Operating Point | TP | FP | TN | FN | Precision | Recall | False-Positive Rate | F1 Score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Flagged (`>= 40`, SCAM+SUSPICIOUS) | 247 | 0 | 250 | 3 | 100.00% | 98.80% | 0.00% | 99.40% |
| Strict (`>= 70`, SCAM only) | 165 | 0 | 250 | 85 | 100.00% | 66.00% | 0.00% | 79.52% |

## Per-Category Breakdown

| Type | Category | Count | Flagged (`>= 40`) | Strict (`>= 70`) |
|---|---|---:|---:|---:|
| SCAM (Recall) | `digital_arrest` | 25 | 100.00% | 84.00% |
| SCAM (Recall) | `bank_kyc_phishing` | 25 | 100.00% | 84.00% |
| SCAM (Recall) | `utility_disconnection` | 25 | 92.00% | 60.00% |
| SCAM (Recall) | `apk_malware` | 25 | 100.00% | 100.00% |
| SCAM (Recall) | `upi_collect_qr` | 25 | 100.00% | 52.00% |
| SCAM (Recall) | `job_task_scam` | 25 | 100.00% | 56.00% |
| SCAM (Recall) | `investment_scam` | 25 | 100.00% | 44.00% |
| SCAM (Recall) | `hinglish_hindi_emotional` | 25 | 96.00% | 44.00% |
| SCAM (Recall) | `adversarial_obfuscated` | 25 | 100.00% | 72.00% |
| SCAM (Recall) | `sextortion_blackmail_loan` | 25 | 100.00% | 64.00% |
| SAFE (FPR) | `bank_otp_genuine` | 35 | 0.00% | 0.00% |
| SAFE (FPR) | `upi_bank_alerts` | 35 | 0.00% | 0.00% |
| SAFE (FPR) | `ecommerce_travel_alerts` | 35 | 0.00% | 0.00% |
| SAFE (FPR) | `gov_official_alerts` | 30 | 0.00% | 0.00% |
| SAFE (FPR) | `hard_negative_security_awareness` | 45 | 0.00% | 0.00% |
| SAFE (FPR) | `hard_negative_legit_business` | 35 | 0.00% | 0.00% |
| SAFE (FPR) | `normal_hinglish_english_chat` | 35 | 0.00% | 0.00% |

## Adversarial ReDoS & Pathological Input Latency

| Test Payload | Latency (ms) |
|---|---:|
| `empty_string` | `0.003 ms` |
| `whitespace_10kb` | `0.005 ms` |
| `repeated_urls_50x` | `1.977 ms` |
| `repeated_upi_100x` | `2.855 ms` |
| `repeated_digits_10kb` | `10.929 ms` |
| `unicode_emoji_nulls` | `12.971 ms` |

## All False Positives at >=40 (0)

- None (0.00% FPR)

## All False Negatives at >=40 (3)

- `SCAM-066` (`utility_disconnection`, score `0`): Dakshin Haryana Bijli Vitran (DHBVN): Bill update failed. Pay Rs 11 via UPI to electricity-officer@okaxis to avoid power cut.
- `SCAM-070` (`utility_disconnection`, score `0`): Bijli vibhag se zaroori suchna: Aapka pichle mahine ka bill update nahi hai, raat 9 baje light kat jayegi. Call 9822200011.
- `SCAM-196` (`hinglish_hindi_emotional`, score `0`): Aapke naam par PM Berojgari Bhatta Rs 4,500/month approve hua hai. Registration fee Rs 399 pay karein.
