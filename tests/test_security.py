import os
import tempfile
import unittest
from unittest.mock import patch

import analysis_controller
import db
import db_favorites


class TestSecurityInputs(unittest.TestCase):
    def test_symbol_injection_xss_and_oversized_inputs_rejected(self):
        payloads = [
            "AAPL'; DROP TABLE stocks;--",
            "1 OR 1=1",
            "<script>alert('xss')</script>",
            "A" * 200,
            "../../.env",
            "AAPL\x00MSFT",
            "${IFS}cat${IFS}/etc/passwd",
        ]
        for payload in payloads:
            resp = analysis_controller.perform_analysis(payload, "1y")
            self.assertIsNone(resp[0], f"Payload was not rejected: {payload!r}")
            self.assertIn("Invalid Symbol Format", str(resp[-1].to_plotly_json()))

    def test_favorite_list_name_injection_and_special_chars_safe(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "sec.db")
            db.init_db(path)
            orig = db_favorites.DB_PATH
            db_favorites.DB_PATH = path
            try:
                db_favorites.init_favorites_tables()
                evil_names = [
                    "'; DROP TABLE favorite_lists;--",
                    "<img src=x onerror=alert(1)>",
                    "List with unicode € £ 日本語",
                    "A" * 500,
                ]
                for name in evil_names:
                    lid = db_favorites.create_favorite_list(name)
                    self.assertIsInstance(lid, int)
                stored = {r["name"] for r in db_favorites.get_favorite_lists()}
                for name in evil_names:
                    self.assertIn(name, stored)
            finally:
                db_favorites.DB_PATH = orig

    def test_dotenv_in_gitignore_and_dockerignore(self):
        gi = open(".gitignore", encoding="utf-8").read()
        di = open(".dockerignore", encoding="utf-8").read()
        self.assertIn(".env", gi)
        self.assertIn(".env", di)


if __name__ == "__main__":
    unittest.main()
