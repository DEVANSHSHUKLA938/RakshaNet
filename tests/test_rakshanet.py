from pathlib import Path
import ast
import json
import os
import tempfile
import unittest

import citizen_shield
import cyber_shield
import enterprise_shield
import warfare_shield


class TestRakshaNet(unittest.TestCase):
    def test_01_cyber_phishing_url(self):
        res = cyber_shield.scan_url_3layer("https://sbi-kyc-update.xyz")
        self.assertIsInstance(res, str)
        self.assertIn("CYBER THREAT", res)
        self.assertIn("1930", res)

    def test_02_nciipc_sector_tagging(self):
        sector = cyber_shield.tag_nciipc_sector("UPI banking and power grid alert")
        self.assertTrue(bool(sector))

    def test_03_warfare_economic_fud(self):
        res = warfare_shield.check_economic_fud("RBI shut down UPI payments nationwide")
        self.assertIsInstance(res, dict)

    def test_04_citizen_panic_card(self):
        tmp_png = os.path.join(tempfile.gettempdir(), "rn_unit_panic.png")
        try:
            citizen_shield.make_family_panic_card(tmp_png)
            self.assertTrue(os.path.exists(tmp_png))
            self.assertGreater(os.path.getsize(tmp_png), 5000)
        finally:
            if os.path.exists(tmp_png):
                os.remove(tmp_png)

    def test_05_enterprise_hmac_and_report(self):
        body, sig = enterprise_shield.sign_webhook_payload(
            {"event": "block", "domain": "sbi-kyc.xyz"}, "test-secret"
        )
        self.assertTrue(
            enterprise_shield.verify_webhook_signature(body, sig, "test-secret")
        )
        rep = enterprise_shield.generate_monthly_telemetry_report()
        self.assertIn("Devansh Shukla", rep["report_text"])

    def test_06_pwa_manifest_valid(self):
        with open("docs/manifest.json", "r", encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertIn("name", manifest)
        self.assertIn("RakshaNet", manifest["name"])

    def test_07_website_hub_and_whatsapp_share(self):
        with open("docs/index.html", "r", encoding="utf-8") as f:
            html = f.read()
        self.assertIn('id="rn-defense-hub"', html)
        self.assertIn("dns-shield.html", html)
        self.assertIn("https://wa.me/?text=", html)
        self.assertIn("Telegram Backup", html)
        self.assertIn("1930", html)

    def test_08_whatsapp_webhook_ast(self):
        with open("main.py", "r", encoding="utf-8") as f:
            src = f.read()
        ast.parse(src)
        self.assertIn("/whatsapp/webhook", src)
        self.assertIn("def do_POST(self):", src)
        self.assertIn("def process_whatsapp_message(", src)




    def test_09_main_import_safe(self):
        import main
        self.assertTrue(hasattr(main, "process_whatsapp_message"))
        self.assertTrue(hasattr(main, "verify_wa_signature"))
        self.assertTrue(hasattr(main, "check_origin_rate_limit"))

    def test_10_wa_signature_and_rate_limit(self):
        import hmac, hashlib, os, main
        prev = os.environ.get("WA_APP_SECRET")
        os.environ["WA_APP_SECRET"] = "unit_secret_33"
        try:
            body = b'{"entry":[]}'
            sig = "sha256=" + hmac.new(b"unit_secret_33", body, hashlib.sha256).hexdigest()
            self.assertTrue(main.verify_wa_signature(body, sig))
            self.assertFalse(main.verify_wa_signature(body, "sha256=invalid"))
        finally:
            if prev is None:
                os.environ.pop("WA_APP_SECRET", None)
            else:
                os.environ["WA_APP_SECRET"] = prev
        ip = "198.51.100.77"
        self.assertTrue(main.check_origin_rate_limit(ip, limit=2, window=60))
        self.assertTrue(main.check_origin_rate_limit(ip, limit=2, window=60))
        self.assertFalse(main.check_origin_rate_limit(ip, limit=2, window=60))

    def test_11_ssrf_and_unified_score(self):
        import cyber_shield, citizen_shield
        self.assertFalse(cyber_shield.is_safe_public_host("http://127.0.0.1"))
        self.assertFalse(cyber_shield.is_safe_public_host("http://169.254.169.254/latest"))
        self.assertTrue(cyber_shield.is_safe_public_host("https://sbi-kyc-update.xyz"))
        self.assertEqual(cyber_shield.score_url("https://sbi-kyc-update.xyz")["status"], "BLOCK")
        self.assertEqual(cyber_shield.score_url("http://127.0.0.1")["risk"], 100)
        self.assertEqual(citizen_shield.audit_smb_website("127.0.0.1")["grade"], "BLOCKED")

    def test_12_frontend_timeout_and_strict_rls(self):
        import re
        html = Path("docs/index.html").read_text(encoding="utf-8")
        self.assertIn("AbortController", html)
        self.assertIn("rnToast(", html)
        self.assertIsNone(re.search(r'(?<![a-zA-Z0-9_.])alert\(', html))
        sql = Path("supabase_step32_rls_strict.sql").read_text(encoding="utf-8")
        self.assertIn("ledger_anon_read_only", sql)
        self.assertIn("ledger_service_role_all", sql)

if __name__ == "__main__":
    unittest.main()
