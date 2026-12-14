import sys
import time
import requests

PAGES_BASE = "https://devanshshukla938.github.io/RakshaNet"
EDGE_BASE = "https://rakshanet-edge.devanshshukla938.workers.dev"


def check_get(url: str) -> None:
    r = requests.get(url, timeout=20)
    assert r.status_code == 200, f"GET {url} returned {r.status_code}"
    assert len(r.text) > 50, f"GET {url} returned empty body"
    print(f"OK [200] {url}")


def check_post(url: str, payload: dict, expected_status: int) -> dict:
    for attempt in (1, 2):
        r = requests.post(url, json=payload, timeout=35)
        if r.status_code in (502, 503, 504) and attempt == 1:
            print(f"Cold-start wake-up on {url}, retrying in 5s...")
            time.sleep(5)
            continue
        assert r.status_code == expected_status, f"POST {url} returned {r.status_code}: {r.text[:200]}"
        print(f"OK [{r.status_code}] {url}")
        return r.json()
    raise AssertionError(f"POST {url} failed after retry")


def main() -> int:
    for path in (
        "/",
        "/guide.html",
        "/shiksha.html",
        "/privacy.html",
        "/api-docs.html",
        "/nav.js",
        "/shield_ui.js",
        "/blocklist.json",
        "/dns_blocklist.txt",
    ):
        check_get(PAGES_BASE + path)

    r1 = check_post(
        EDGE_BASE + "/v1/citizen/scam-check",
        {"text": "CBI Digital Arrest! Verify PAN ABCDE1234F or pay immediately.", "lang": "en"},
        200,
    )
    assert r1.get("ok") is True and r1.get("pii_redacted") is True, r1
    assert r1["result"]["verdict"] == "SCAM", r1

    r2 = check_post(
        EDGE_BASE + "/v1/citizen/upi-qr-check",
        {"uri": "upi://pay?pa=scam@ybl&pn=Cashback&am=5000&tn=Refund"},
        200,
    )
    assert r2.get("ok") is True, r2

    r3 = check_post(
        EDGE_BASE + "/v1/b2b/scam-check",
        {"text": "test"},
        401,
    )
    assert r3.get("ok") is False, r3

    print("ALL_LIVE_SMOKE_TESTS_PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
