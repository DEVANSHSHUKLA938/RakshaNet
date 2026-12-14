# RakshaNet Scam Shield — Brutal Evaluation & Capacity Report

- **Dataset:** `eval_dataset.jsonl` (500 unique Indian messages: 250 Scams + 250 Safe/Hard-Negatives)
- **Latency:** p50 = `0.169 ms` | p95 = `0.253 ms` | p99 = `0.315 ms` | max = `0.361 ms`
- **Sustained Throughput (1-Core):** `4173.7 req/s` (2,000 reqs in `0.48s`, Peak Traced RAM `0.01 MB`)
- **Concurrent Throughput (8 Workers):** `5618.1 req/s` (`1000/1000` OK in `0.18s`)

## Accuracy Summary

| Operating Point | TP | FP | TN | FN | Precision | Recall | False-Positive Rate | F1 Score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Flagged (`>= 40`, SCAM+SUSPICIOUS) | 250 | 0 | 250 | 0 | 100.00% | 100.00% | 0.00% | 100.00% |
| Strict (`>= 70`, SCAM only) | 166 | 0 | 250 | 84 | 100.00% | 66.40% | 0.00% | 79.81% |

## Per-Category Breakdown

| Type | Category | Count | Flagged (`>= 40`) | Strict (`>= 70`) |
|---|---|---:|---:|---:|
| SCAM (Recall) | `digital_arrest` | 25 | 100.00% | 84.00% |
| SCAM (Recall) | `bank_kyc_phishing` | 25 | 100.00% | 84.00% |
| SCAM (Recall) | `utility_disconnection` | 25 | 100.00% | 64.00% |
| SCAM (Recall) | `apk_malware` | 25 | 100.00% | 100.00% |
| SCAM (Recall) | `upi_collect_qr` | 25 | 100.00% | 52.00% |
| SCAM (Recall) | `job_task_scam` | 25 | 100.00% | 56.00% |
| SCAM (Recall) | `investment_scam` | 25 | 100.00% | 44.00% |
| SCAM (Recall) | `hinglish_hindi_emotional` | 25 | 100.00% | 44.00% |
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
| `repeated_urls_50x` | `2.102 ms` |
| `repeated_upi_100x` | `3.015 ms` |
| `repeated_digits_10kb` | `11.783 ms` |
| `unicode_emoji_nulls` | `13.820 ms` |

## All False Positives at >=40 (0)

- None (0.00% FPR)

## All False Negatives at >=40 (0)

- None (100.00% Recall)
