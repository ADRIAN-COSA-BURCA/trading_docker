# trading_modular/db_favorites.py

import contextlib
import logging
import os
import sqlite3

logger = logging.getLogger(__name__)

DB_PATH = os.getenv("TRADING_DB_PATH") or os.path.join(os.path.dirname(__file__), "trading_data.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 30000;")
    return conn


def init_favorites_tables():
    with contextlib.closing(get_connection()) as conn:
        with conn:
            cur = conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS favorite_lists (
                    list_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS favorite_stocks (
                    fav_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    list_id INTEGER NOT NULL,
                    stock_id INTEGER NOT NULL,
                    symbol TEXT NOT NULL,
                    name TEXT,
                    current_price REAL,
                    week52_high REAL,
                    week52_low REAL,
                    sector TEXT,
                    market_cap REAL,
                    pe_ratio REAL,
                    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(list_id) REFERENCES favorite_lists(list_id) ON DELETE CASCADE
                )
            """)
            cur.execute(
                "INSERT OR IGNORE INTO favorite_lists (name) VALUES (?)",
                ("My Favorites",)
            )


def create_favorite_list(name):
    with contextlib.closing(get_connection()) as conn:
        with conn:
            cur = conn.cursor()
            cur.execute("INSERT INTO favorite_lists (name) VALUES (?)", (name,))
            return cur.lastrowid


def add_stock_to_favorites(list_id, stock_id, symbol, name,
                           current_price=None, week52_high=None, week52_low=None,
                           sector=None, market_cap=None, pe_ratio=None):
    with contextlib.closing(get_connection()) as conn:
        with conn:
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO favorite_stocks 
                (list_id, stock_id, symbol, name, current_price, week52_high, week52_low, sector, market_cap, pe_ratio)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                list_id, stock_id, symbol, name, current_price,
                week52_high, week52_low, sector, market_cap, pe_ratio
            ))


def delete_favorite_stock(fav_id):
    """Remove a stock from favorites by its fav_id."""
    with contextlib.closing(get_connection()) as conn:
        with conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM favorite_stocks WHERE fav_id = ?", (fav_id,))


def delete_favorite_list(list_id):
    """Delete a favorites list by its list_id (except My Favorites)."""
    with contextlib.closing(get_connection()) as conn:
        with conn:
            cur = conn.cursor()
            cur.execute(
                "DELETE FROM favorite_lists WHERE list_id = ? AND name != 'My Favorites'",
                (list_id,),
            )


def get_favorite_lists():
    with contextlib.closing(get_connection()) as conn:
        return conn.execute(
            "SELECT list_id, name FROM favorite_lists ORDER BY created_at"
        ).fetchall()


def get_favorite_stocks(list_id):
    with contextlib.closing(get_connection()) as conn:
        return conn.execute(
            "SELECT * FROM favorite_stocks WHERE list_id = ? ORDER BY added_at DESC",
            (list_id,)
        ).fetchall()


def get_all_favorite_stocks():
    """Get all unique favorite stocks across all lists - CORRECTED VERSION"""
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT f.fav_id, f.stock_id, f.symbol, f.name,
                   f.current_price, f.week52_high, f.week52_low,
                   f.market_cap, f.pe_ratio, f.sector
            FROM favorite_stocks f
            ORDER BY f.added_at DESC
        """)
        results = cursor.fetchall()
        return [{
            "fav_id": row[0],
            "stock_id": row[1],
            "symbol": row[2],
            "name": row[3],
            "current_price": row[4],
            "week52_high": row[5],
            "week52_low": row[6],
            "market_cap": row[7],
            "pe_ratio": row[8],
            "sector": row[9]
        } for row in results]
    except Exception as e:
        logger.error("Error getting all favorite stocks: %s", e)
        return []
    finally:
        if conn is not None:
            conn.close()


def update_favorite_stock_data(fav_id, current_price=None, week52_high=None,
                               week52_low=None, market_cap=None, pe_ratio=None,
                               sector=None, name=None):
    """Update favorite stock data with fresh values - ENHANCED VERSION"""
    try:
        with contextlib.closing(get_connection()) as conn:
            with conn:
                cur = conn.cursor()

                # Build dynamic update query
                update_fields = []
                values = []

                if current_price is not None:
                    update_fields.append("current_price = ?")
                    values.append(current_price)
                if week52_high is not None:
                    update_fields.append("week52_high = ?")
                    values.append(week52_high)
                if week52_low is not None:
                    update_fields.append("week52_low = ?")
                    values.append(week52_low)
                if market_cap is not None:
                    update_fields.append("market_cap = ?")
                    values.append(market_cap)
                if pe_ratio is not None:
                    update_fields.append("pe_ratio = ?")
                    values.append(pe_ratio)
                if sector is not None:
                    update_fields.append("sector = ?")
                    values.append(sector)
                if name is not None:
                    update_fields.append("name = ?")
                    values.append(name)

                if update_fields:
                    values.append(fav_id)
                    query = f"""
                        UPDATE favorite_stocks 
                        SET {', '.join(update_fields)}
                        WHERE fav_id = ?
                    """

                    logger.debug("SQL Query: %s | Values: %s", query.strip(), values)

                    result = cur.execute(query, values)
                    rows_affected = result.rowcount

                    logger.debug("Updated favorite stock fav_id=%s, rows_affected=%s", fav_id, rows_affected)

                    if rows_affected == 0:
                        logger.warning("No rows updated for fav_id=%s", fav_id)
                else:
                    logger.debug("No fields to update for fav_id=%s", fav_id)

    except Exception as e:
        logger.error("Error updating favorite stock fav_id=%s: %s", fav_id, e)
        raise



