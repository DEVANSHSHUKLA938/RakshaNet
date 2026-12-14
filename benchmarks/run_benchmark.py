import concurrent.futures
import json
import math
import sys
import time
import tracemalloc
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scam_shield import analyze_scam_message  # noqa: E402

DATASET_PATH = ROOT / "benchmarks" / "eval_dataset.jsonl"
REPORT_PATH = ROOT / "benchmarks" / "BENCHMARK_REPORT.md"


def percentile(sorted_vals: List[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(math.ceil(p * len(sorted_vals))) - 1))
    return sorted_vals[idx]


def compute_metrics(
    results: List[Dict[str, Any]], threshold: int
) -> Tuple[Dict[str, float], List[Dict[str, Any]], List[Dict[str, Any]]]:
    tp = fp = tn = fn = 0
    false_positives: List[Dict[str, Any]] = []
    false_negatives: List[Dict[str, Any]] = []

    for r in results:
        pred = 1 if r["risk_score"] >= threshold else 0
        actual = r["label"]
        if pred == 1 and actual == 1:
            tp += 1
        elif pred == 1 and actual == 0:
            fp += 1
            false_positives.append(r)
        elif pred == 0 and actual == 0:
            tn += 1
        else:
            fn += 1
            false_negatives.append(r)

    precision = (tp / (tp + fp) * 100.0) if (tp + fp) else 0.0
    recall = (tp / (tp + fn) * 100.0) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    fpr = (fp / (fp + tn) * 100.0) if (fp + tn) else 0.0
    accuracy = ((tp + tn) / len(results) * 100.0) if results else 0.0

    return (
        {
            "tp": tp,
            "fp": fp,
            "tn": tn,
            "fn": fn,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "fpr": fpr,
            "accuracy": accuracy,
        },
        false_positives,
        false_negatives,
    )


def run_capacity_and_redos(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    # 1. Sustained 2,000 sequential requests + memory check
    tracemalloc.start()
    t0 = time.perf_counter()
    for i in range(2000):
        analyze_scam_message(rows[i % len(rows)]["text"], language="hinglish")
    seq_dt = time.perf_counter() - t0
    current_mem, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    seq_rps = 2000.0 / seq_dt if seq_dt > 0 else 0.0

    # 2. Concurrent 8-worker stress test (1,000 requests)
    payloads = [rows[i % len(rows)]["text"] for i in range(1000)]
    t1 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        outs = list(pool.map(lambda txt: analyze_scam_message(txt, "hinglish"), payloads))
    conc_dt = time.perf_counter() - t1
    conc_ok = sum(1 for o in outs if o.get("ok") is True)
    conc_rps = 1000.0 / conc_dt if conc_dt > 0 else 0.0

    # 3. Adversarial ReDoS & pathological payloads
    pathological = {
        "empty_string": "",
        "whitespace_10kb": " \n\t " * 2500,
        "repeated_urls_50x": "Check " + " ".join(f"http://fake-kyc-{i}.xyz/login" for i in range(50)),
        "repeated_upi_100x": "Pay " + " ".join(f"user{i}@okaxis" for i in range(100)),
        "repeated_digits_10kb": "9876543210 " * 1000,
        "unicode_emoji_nulls": ("\x00\u200b🚨⚠️KYC OTP UPI " * 300),
    }
    redos_results: Dict[str, float] = {}
    for name, payload in pathological.items():
        ts = time.perf_counter()
        res = analyze_scam_message(payload, language="hinglish")
        dt_ms = (time.perf_counter() - ts) * 1000.0
        if "verdict" not in res:
            raise AssertionError(f"Missing verdict on pathological input: {name}")
        redos_results[name] = dt_ms

    return {
        "seq_rps": seq_rps,
        "seq_time_s": seq_dt,
        "peak_mem_mb": peak_mem / (1024 * 1024),
        "current_mem_mb": current_mem / (1024 * 1024),
        "conc_rps": conc_rps,
        "conc_time_s": conc_dt,
        "conc_ok": conc_ok,
        "redos_ms": redos_results,
    }


def main() -> None:
    rows = [
        json.loads(line)
        for line in DATASET_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    analyze_scam_message("Warmup OTP 123456 for HDFC Bank", language="hinglish")

    results: List[Dict[str, Any]] = []
    latencies_ms: List[float] = []

    for row in rows:
        t0 = time.perf_counter()
        out = analyze_scam_message(row["text"], language="hinglish")
        dt_ms = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(dt_ms)
        results.append(
            {
                "id": row["id"],
                "label": int(row["label"]),
                "category": row["category"],
                "text": row["text"],
                "verdict": out.get("verdict", "UNKNOWN"),
                "risk_score": int(out.get("risk_score", 0)),
                "primary_category": out.get("primary_category", "NONE"),
                "latency_ms": dt_ms,
            }
        )

    sorted_lat = sorted(latencies_ms)
    p50 = percentile(sorted_lat, 0.50)
    p95 = percentile(sorted_lat, 0.95)
    p99 = percentile(sorted_lat, 0.99)
    max_lat = max(sorted_lat) if sorted_lat else 0.0

    flagged_m, flagged_fp, flagged_fn = compute_metrics(results, threshold=40)
    strict_m, strict_fp, strict_fn = compute_metrics(results, threshold=70)

    cat_stats: Dict[str, Dict[str, int]] = defaultdict(lambda: {"total": 0, "flagged": 0, "strict": 0, "label": 0})
    for r in results:
        c = r["category"]
        cat_stats[c]["total"] += 1
        cat_stats[c]["label"] = r["label"]
        if r["risk_score"] >= 40:
            cat_stats[c]["flagged"] += 1
        if r["risk_score"] >= 70:
            cat_stats[c]["strict"] += 1

    stress = run_capacity_and_redos(rows)

    print("=== RAKSHANET BRUTAL 500-MSG BENCHMARK & STRESS TEST ===")
    print(f"Dataset: {len(results)} messages ({sum(r['label']==1 for r in results)} scam, {sum(r['label']==0 for r in results)} safe)")
    print(f"Latency (ms): p50={p50:.3f} ms | p95={p95:.3f} ms | p99={p99:.3f} ms | max={max_lat:.3f} ms\n")

    for name, m, fps, fns in [
        ("Flagged (risk_score >= 40: SCAM + SUSPICIOUS)", flagged_m, flagged_fp, flagged_fn),
        ("Strict Scam (risk_score >= 70: SCAM only)", strict_m, strict_fp, strict_fn),
    ]:
        print(f"--- {name} ---")
        print(
            f"TP={m['tp']} FP={m['fp']} TN={m['tn']} FN={m['fn']} | "
            f"Precision={m['precision']:.2f}% | Recall={m['recall']:.2f}% | "
            f"FPR={m['fpr']:.2f}% | F1={m['f1']:.2f}%"
        )
    print()

    print("--- Category Breakdown (Flagged >= 40 | Strict >= 70) ---")
    for cat, st in cat_stats.items():
        role = "SCAM" if st["label"] == 1 else "SAFE"
        f_pct = st["flagged"] / st["total"] * 100.0
        s_pct = st["strict"] / st["total"] * 100.0
        metric_name = "Recall" if st["label"] == 1 else "FPR   "
        print(f"  [{role}] {cat:<34} n={st['total']:<2} | {metric_name} >=40: {f_pct:6.2f}% | >=70: {s_pct:6.2f}%")

    print("\n--- Capacity & ReDoS Stress Test ---")
    print(f"  Sequential (2,000 reqs): {stress['seq_rps']:.1f} req/s ({stress['seq_time_s']:.2f}s) | Peak Trace RAM: {stress['peak_mem_mb']:.2f} MB")
    print(f"  Concurrent 8-Thread (1,000 reqs): {stress['conc_rps']:.1f} req/s ({stress['conc_time_s']:.2f}s) | OK: {stress['conc_ok']}/1000")
    print("  Adversarial ReDoS / Pathological Inputs:")
    for k, v in stress["redos_ms"].items():
        print(f"    - {k:<24}: {v:.3f} ms")

    print(f"\nTop 10 False Positives (>=40): {len(flagged_fp)} total")
    for x in flagged_fp[:10]:
        print(f"  - {x['id']} ({x['category']}) score={x['risk_score']} [{x['verdict']}]: {x['text'][:70]}...")

    print(f"\nTop 10 False Negatives (<40): {len(flagged_fn)} total")
    for x in flagged_fn[:10]:
        print(f"  - {x['id']} ({x['category']}) score={x['risk_score']} [{x['verdict']}]: {x['text'][:70]}...")

    md_lines = [
        "# RakshaNet Scam Shield — Brutal Evaluation & Capacity Report",
        "",
        f"- **Dataset:** `{DATASET_PATH.name}` ({len(results)} unique Indian messages: 250 Scams + 250 Safe/Hard-Negatives)",
        f"- **Latency:** p50 = `{p50:.3f} ms` | p95 = `{p95:.3f} ms` | p99 = `{p99:.3f} ms` | max = `{max_lat:.3f} ms`",
        f"- **Sustained Throughput (1-Core):** `{stress['seq_rps']:.1f} req/s` (2,000 reqs in `{stress['seq_time_s']:.2f}s`, Peak Traced RAM `{stress['peak_mem_mb']:.2f} MB`)",
        f"- **Concurrent Throughput (8 Workers):** `{stress['conc_rps']:.1f} req/s` (`{stress['conc_ok']}/1000` OK in `{stress['conc_time_s']:.2f}s`)",
        "",
        "## Accuracy Summary",
        "",
        "| Operating Point | TP | FP | TN | FN | Precision | Recall | False-Positive Rate | F1 Score |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        f"| Flagged (`>= 40`, SCAM+SUSPICIOUS) | {flagged_m['tp']} | {flagged_m['fp']} | {flagged_m['tn']} | {flagged_m['fn']} | {flagged_m['precision']:.2f}% | {flagged_m['recall']:.2f}% | {flagged_m['fpr']:.2f}% | {flagged_m['f1']:.2f}% |",
        f"| Strict (`>= 70`, SCAM only) | {strict_m['tp']} | {strict_m['fp']} | {strict_m['tn']} | {strict_m['fn']} | {strict_m['precision']:.2f}% | {strict_m['recall']:.2f}% | {strict_m['fpr']:.2f}% | {strict_m['f1']:.2f}% |",
        "",
        "## Per-Category Breakdown",
        "",
        "| Type | Category | Count | Flagged (`>= 40`) | Strict (`>= 70`) |",
        "|---|---|---:|---:|---:|",
    ]
    for cat, st in cat_stats.items():
        role = "SCAM (Recall)" if st["label"] == 1 else "SAFE (FPR)"
        f_pct = st["flagged"] / st["total"] * 100.0
        s_pct = st["strict"] / st["total"] * 100.0
        md_lines.append(f"| {role} | `{cat}` | {st['total']} | {f_pct:.2f}% | {s_pct:.2f}% |")

    md_lines.extend([
        "",
        "## Adversarial ReDoS & Pathological Input Latency",
        "",
        "| Test Payload | Latency (ms) |",
        "|---|---:|",
    ])
    for k, v in stress["redos_ms"].items():
        md_lines.append(f"| `{k}` | `{v:.3f} ms` |")

    md_lines.extend(["", f"## All False Positives at >=40 ({len(flagged_fp)})", ""])
    if flagged_fp:
        for x in flagged_fp:
            md_lines.append(f"- `{x['id']}` (`{x['category']}`, score `{x['risk_score']}`): {x['text']}")
    else:
        md_lines.append("- None (0.00% FPR)")

    md_lines.extend(["", f"## All False Negatives at >=40 ({len(flagged_fn)})", ""])
    if flagged_fn:
        for x in flagged_fn:
            md_lines.append(f"- `{x['id']}` (`{x['category']}`, score `{x['risk_score']}`): {x['text']}")
    else:
        md_lines.append("- None (100.00% Recall)")

    REPORT_PATH.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"\nREPORT_WRITTEN: {REPORT_PATH}")


if __name__ == "__main__":
    main()
