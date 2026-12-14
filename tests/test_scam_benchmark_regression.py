import json
import math
import time
import unittest
from pathlib import Path

from scam_shield import analyze_scam_message

DATASET_PATH = Path(__file__).resolve().parent.parent / "benchmarks" / "eval_dataset.jsonl"


class TestScamBenchmarkRegression(unittest.TestCase):
    def test_500_msg_accuracy_and_latency_gates(self) -> None:
        self.assertTrue(DATASET_PATH.exists(), "benchmarks/eval_dataset.jsonl missing")
        rows = [
            json.loads(line)
            for line in DATASET_PATH.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.assertGreaterEqual(len(rows), 500)

        analyze_scam_message("Warmup HDFC OTP 123456", language="hinglish")
        tp = fp = tn = fn = 0
        latencies = []

        for r in rows:
            t0 = time.perf_counter()
            out = analyze_scam_message(r["text"], language="hinglish")
            latencies.append((time.perf_counter() - t0) * 1000.0)
            pred = 1 if out["risk_score"] >= 40 else 0
            actual = int(r["label"])
            if pred == 1 and actual == 1:
                tp += 1
            elif pred == 1 and actual == 0:
                fp += 1
            elif pred == 0 and actual == 0:
                tn += 1
            else:
                fn += 1

        recall = tp / (tp + fn) * 100.0
        fpr = fp / (fp + tn) * 100.0
        latencies.sort()
        p95 = latencies[min(len(latencies) - 1, int(math.ceil(0.95 * len(latencies))) - 1)]

        self.assertGreaterEqual(recall, 95.0, f"Recall dropped to {recall:.2f}%")
        self.assertLessEqual(fpr, 0.5, f"FPR rose to {fpr:.2f}%")
        self.assertLess(p95, 2.0, f"p95 latency too slow: {p95:.3f} ms")


if __name__ == "__main__":
    unittest.main()
