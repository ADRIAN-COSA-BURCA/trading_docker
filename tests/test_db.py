import os
import tempfile
import unittest

import db
import db_favorites


class TestDatabasePersistence(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test_app.db")
        db.init_db(self.db_path)
        self._orig = db_favorites.DB_PATH
        db_favorites.DB_PATH = self.db_path
        db_favorites.init_favorites_tables()

    def tearDown(self):
        db_favorites.DB_PATH = self._orig
        self.tmpdir.cleanup()

    def test_crud_lists_and_stocks_persist_across_connections(self):
        sid = db.upsert_stock("AAPL", name="Apple Inc.", latest_price=190.0, db_path=self.db_path)
        list_id = db_favorites.create_favorite_list("Core Holdings")
        db_favorites.add_stock_to_favorites(list_id, sid, "AAPL", "Apple Inc.", current_price=190.0)

        lists = db_favorites.get_favorite_lists()
        self.assertTrue(any(r["name"] == "Core Holdings" for r in lists))

        stocks = db_favorites.get_favorite_stocks(list_id)
        self.assertEqual(len(stocks), 1)
        self.assertEqual(stocks[0]["symbol"], "AAPL")

        db_favorites.delete_favorite_stock(stocks[0]["fav_id"])
        self.assertEqual(len(db_favorites.get_favorite_stocks(list_id)), 0)

    def test_parameterized_queries_treat_sql_injection_as_literal(self):
        evil_name = "Test'; DROP TABLE favorite_stocks;--"
        list_id = db_favorites.create_favorite_list(evil_name)
        lists = db_favorites.get_favorite_lists()
        self.assertTrue(any(r["name"] == evil_name for r in lists))
        # Table must still exist and be queryable
        self.assertEqual(db_favorites.get_favorite_stocks(list_id), [])


if __name__ == "__main__":
    unittest.main()
