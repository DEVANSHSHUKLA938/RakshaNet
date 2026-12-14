import contextlib
import io
import os
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import scam_shield
import apk_scanner
import qr_ocr_shield
import threat_feed_sync
import whatsapp_bot
import regional_tts_shorts
import meta_sync
import deepfake_shield
import evidence_vault
import pii_hygiene
import owasp_lite_scanner
import b2b_api


def _run_module_self_tests(module) -> str:
    assert hasattr(module, "_run_self_tests"), f"{module.__name__} missing _run_self_tests()"
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        module._run_self_tests()
    return buf.getvalue()


class TestPhase2To4Modules(unittest.TestCase):
    def test_01_scam_shield(self):
        out = _run_module_self_tests(scam_shield)
        self.assertIn("PASSED", out)

    def test_02_apk_scanner(self):
        out = _run_module_self_tests(apk_scanner)
        self.assertIn("PASSED", out)

    def test_03_qr_ocr_shield(self):
        out = _run_module_self_tests(qr_ocr_shield)
        self.assertIn("PASSED", out)

    def test_04_threat_feed_sync(self):
        out = _run_module_self_tests(threat_feed_sync)
        self.assertIn("PASSED", out)

    def test_05_whatsapp_bot(self):
        out = _run_module_self_tests(whatsapp_bot)
        self.assertIn("PASSED", out)

    def test_06_regional_tts_shorts(self):
        out = _run_module_self_tests(regional_tts_shorts)
        self.assertIn("PASSED", out)

    def test_07_meta_sync(self):
        out = _run_module_self_tests(meta_sync)
        self.assertIn("PASSED", out)

    def test_08_deepfake_shield(self):
        out = _run_module_self_tests(deepfake_shield)
        self.assertIn("PASSED", out)

    def test_09_evidence_vault(self):
        out = _run_module_self_tests(evidence_vault)
        self.assertIn("PASSED", out)

    def test_10_pii_hygiene(self):
        out = _run_module_self_tests(pii_hygiene)
        self.assertIn("PASSED", out)

    def test_11_owasp_lite_scanner(self):
        out = _run_module_self_tests(owasp_lite_scanner)
        self.assertIn("PASSED", out)

    def test_12_b2b_api(self):
        out = _run_module_self_tests(b2b_api)
        self.assertIn("PASSED", out)

    def test_13_static_pages_extension_and_sql(self):
        required_files = [
            "docs/index.html",
            "docs/guide.html",
            "docs/shiksha.html",
            "docs/privacy.html",
            "docs/api-docs.html",
            "docs/widget.js",
            "extension/manifest.json",
            "supabase_scam_ledger.sql",
        ]
        for rel_path in required_files:
            full_path = ROOT_DIR / rel_path
            self.assertTrue(full_path.exists(), f"Missing required file: {rel_path}")
            content = full_path.read_text(encoding="utf-8")
            self.assertGreater(len(content), 100, f"File unexpectedly short: {rel_path}")

        for lang_page in ("docs/guide.html", "docs/shiksha.html"):
            html = (ROOT_DIR / lang_page).read_text(encoding="utf-8")
            self.assertNotIn("innerHTML", html, f"Unsafe innerHTML found in {lang_page}")
            for lang in ("en", "hi", "mr", "ta", "te", "gu", "bn"):
                self.assertIn(f'data-lang="{lang}"', html, f"Missing {lang} in {lang_page}")


if __name__ == "__main__":
    unittest.main()
