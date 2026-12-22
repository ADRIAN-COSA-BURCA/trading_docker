import os
import sqlite3
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import ai_engine
import db
import db_favorites


class TestSQLiteDatabases(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test_trading.db")
        db.init_db(self.db_path)

        self._orig_fav_path = db_favorites.DB_PATH
        db_favorites.DB_PATH = self.db_path
        db_favorites.init_favorites_tables()

    def tearDown(self):
        db_favorites.DB_PATH = self._orig_fav_path
        self.tmpdir.cleanup()

    def test_wal_and_indexes_created(self):
        conn = sqlite3.connect(self.db_path)
        try:
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
            indexes = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='index'"
                ).fetchall()
            }
        finally:
            conn.close()
        self.assertEqual(mode.lower(), "wal")
        self.assertIn("idx_analysis_results_stock_ts", indexes)
        self.assertIn("idx_financials_stock", indexes)
        self.assertIn("idx_favorite_stocks_list_symbol", indexes)

    def test_upsert_stock_and_delete_favorite_list_protects_default(self):
        sid = db.upsert_stock("TEST", name="Test Corp", latest_price=123.45, db_path=self.db_path)
        self.assertIsInstance(sid, int)
        # Update same stock
        sid2 = db.upsert_stock("TEST", name="Test Corp Updated", latest_price=130.0, db_path=self.db_path)
        self.assertEqual(sid, sid2)

        lists = db_favorites.get_favorite_lists()
        default_id = next(r["list_id"] for r in lists if r["name"] == "My Favorites")
        # Attempting to delete My Favorites should be a no-op
        db_favorites.delete_favorite_list(default_id)
        lists_after = db_favorites.get_favorite_lists()
        self.assertTrue(any(r["name"] == "My Favorites" for r in lists_after))

        # Custom list cascade-deletes its stocks (FK ON)
        custom_id = db_favorites.create_favorite_list("Tech Watch")
        db_favorites.add_stock_to_favorites(custom_id, sid, "TEST", "Test Corp")
        self.assertEqual(len(db_favorites.get_favorite_stocks(custom_id)), 1)
        db_favorites.delete_favorite_list(custom_id)
        self.assertEqual(len(db_favorites.get_favorite_stocks(custom_id)), 0)


class TestAIEngine(unittest.TestCase):
    def test_enrich_facts_supports_gbp_pence_currency(self):
        enriched = ai_engine._enrich_facts({"currency": "GBp", "ma_200": 150.5})
        self.assertEqual(enriched["ma_200"], "£150.50")

    def test_sanitize_bullets_drops_directives(self):
        bullets = [
            "Shares trade above their 200-day average.",
            "Buy this stock on the next dip.",
            "You should reduce exposure ahead of earnings.",
        ]
        cleaned = ai_engine._sanitize_bullets(bullets)
        self.assertEqual(cleaned, ["Shares trade above their 200-day average."])

    def test_generate_stock_insights_sanitizes_unexpected_error(self):
        fake_client = MagicMock()
        fake_client.chat.completions.create.side_effect = RuntimeError("sk-secret-internal-error")
        with patch.object(ai_engine, "_get_client", return_value=fake_client):
            result = ai_engine.generate_stock_insights("AAPL", {"sector": "Technology"})
        self.assertEqual(len(result), 1)
        self.assertNotIn("sk-secret-internal-error", result[0])
        self.assertIn("unexpected error", result[0])

    def test_generate_stock_insights_drops_truncated_bullet(self):
        fake_response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason="length",
                    message=SimpleNamespace(
                        content="- Bullet one is complete.\n- Bullet two is complete.\n- Truncated..."
                    ),
                )
            ],
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=50, total_tokens=150),
        )
        fake_client = MagicMock()
        fake_client.chat.completions.create.return_value = fake_response
        with patch.object(ai_engine, "_get_client", return_value=fake_client):
            result = ai_engine.generate_stock_insights("AAPL", {"sector": "Technology"})
        self.assertEqual(result, ["Bullet one is complete.", "Bullet two is complete."])


if __name__ == "__main__":
    unittest.main()
