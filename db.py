# trading_modular/db.py

import contextlib
import sqlite3
import os
import json
import datetime
from typing import Optional, List, Dict, Any

DEFAULT_DB_FILENAME = os.getenv(
    "TRADING_DB_PATH",
    os.path.join(os.path.dirname(__file__), "trading_data.db")
)


def get_db_path(db_path: Optional[str] = None) -> str:
    return db_path or os.getenv("TRADING_DB_PATH") or DEFAULT_DB_FILENAME


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    """
    Returns a new sqlite3 connection. Caller should close it after use.
    """
    path = get_db_path(db_path)
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    # enable foreign keys and busy timeout for local concurrency
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 30000;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


def init_db(db_path: Optional[str] = None) -> str:
    """
    Create DB file and all tables if they do not exist.
    Returns the DB path.
    """
    path = get_db_path(db_path)
    db_dir = os.path.dirname(path)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    conn = get_connection(path)
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        cur = conn.cursor()

        # Tables: stocks, price_series, indicators, financials,
        # analysis_results, favorites_lists, favorites_items, ml_features (optional)
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS stocks (
                stock_id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL UNIQUE,
                name TEXT,
                exchange TEXT,
                sector TEXT,
                industry TEXT,
                market_cap REAL,
                shares_outstanding REAL,
                latest_price REAL,
                latest_price_ts TEXT,
                fifty_two_week_high REAL,
                fifty_two_week_low REAL,
                pe_ratio REAL,
                forward_pe REAL,
                avg_volume REAL,
                beta REAL,
                dividend_yield REAL,
                raw_info_json TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT
            );

            CREATE TABLE IF NOT EXISTS price_series (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stock_id INTEGER NOT NULL,
                dt TEXT NOT NULL,
                open REAL,
                high REAL,
                low REAL,
                close REAL,
                adj_close REAL,
                volume INTEGER,
                FOREIGN KEY(stock_id) REFERENCES stocks(stock_id) ON DELETE CASCADE
            );

            -- unique index so we can INSERT OR REPLACE on (stock, date)
            CREATE UNIQUE INDEX IF NOT EXISTS idx_price_series_stock_dt ON price_series (stock_id, dt);

            CREATE TABLE IF NOT EXISTS indicators (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stock_id INTEGER NOT NULL,
                dt TEXT NOT NULL,
                rsi_14 REAL,
                macd REAL,
                macd_signal REAL,
                ema_short REAL,
                ema_long REAL,
                atr REAL,
                mfi REAL,
                bollinger_upper REAL,
                bollinger_lower REAL,
                raw_json TEXT,
                FOREIGN KEY(stock_id) REFERENCES stocks(stock_id) ON DELETE CASCADE
            );

            CREATE UNIQUE INDEX IF NOT EXISTS idx_indicators_stock_dt ON indicators (stock_id, dt);

            CREATE TABLE IF NOT EXISTS financials (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stock_id INTEGER NOT NULL,
                period_label TEXT,
                period_type TEXT,
                revenue REAL,
                net_income REAL,
                eps REAL,
                operating_cash_flow REAL,
                free_cash_flow REAL,
                total_assets REAL,
                total_equity REAL,
                total_debt REAL,
                raw_json TEXT,
                reported_date TEXT,
                FOREIGN KEY(stock_id) REFERENCES stocks(stock_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS analysis_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stock_id INTEGER NOT NULL,
                run_ts TEXT NOT NULL,
                score REAL,
                summary_json TEXT,
                explanations_json TEXT,
                candlestick_json TEXT,
                rsi_fig_json TEXT,
                intraday_json TEXT,
                FOREIGN KEY(stock_id) REFERENCES stocks(stock_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS favorites_lists (
                list_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT,
                is_default INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS favorites_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                list_id INTEGER NOT NULL,
                stock_id INTEGER NOT NULL,
                added_at TEXT DEFAULT (datetime('now')),
                note TEXT,
                snapshot_analysis_id INTEGER,
                FOREIGN KEY(list_id) REFERENCES favorites_lists(list_id) ON DELETE CASCADE,
                FOREIGN KEY(stock_id) REFERENCES stocks(stock_id) ON DELETE CASCADE,
                FOREIGN KEY(snapshot_analysis_id) REFERENCES analysis_results(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS ml_features (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stock_id INTEGER,
                feature_ts TEXT,
                feature_json TEXT,
                label REAL,
                source TEXT
            );

            CREATE TABLE IF NOT EXISTS favorite_lists (
                list_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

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
            );
            """
        )

        # Helpful indexes (non-destructive)
        cur.executescript(
            """
            CREATE INDEX IF NOT EXISTS idx_stocks_symbol ON stocks(symbol);
            CREATE INDEX IF NOT EXISTS idx_price_series_stock ON price_series(stock_id);
            CREATE INDEX IF NOT EXISTS idx_indicators_stock ON indicators(stock_id);
            CREATE INDEX IF NOT EXISTS idx_favorites_list ON favorites_items(list_id);
            CREATE INDEX IF NOT EXISTS idx_analysis_results_stock_ts ON analysis_results(stock_id, run_ts);
            CREATE INDEX IF NOT EXISTS idx_financials_stock ON financials(stock_id);
            CREATE INDEX IF NOT EXISTS idx_favorite_stocks_list ON favorite_stocks(list_id);
            CREATE INDEX IF NOT EXISTS idx_favorite_stocks_list_symbol ON favorite_stocks(list_id, symbol);
            """
        )

        # Create default "My Favorites" list if not exists
        cur.execute("SELECT list_id FROM favorites_lists WHERE name = ?", ("My Favorites",))
        if not cur.fetchone():
            cur.execute(
                "INSERT INTO favorites_lists (name, description, is_default) VALUES (?, ?, ?)",
                ("My Favorites", "Default favorites list", 1)
            )

        conn.commit()
        return path
    finally:
        conn.close()


# ----- Basic helpers & CRUD operations -----

def remove_from_favorites(item_id: int, db_path: Optional[str] = None) -> None:
    with contextlib.closing(get_connection(db_path)) as conn:
        with conn:
            conn.execute("DELETE FROM favorites_items WHERE id = ?", (item_id,))


def get_all_favorite_lists_with_items(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Returns: [
        {
            "list_id": 1,
            "name": "My Favorites",
            "items": [ {row from get_favorites_for_list}, ... ]
        },
        ...
    ]
    """
    lists = get_favorite_lists(db_path)
    for l in lists:
        l["items"] = get_favorites_for_list(l["list_id"], db_path)
    return lists


def upsert_stock(
    symbol: str,
    name: Optional[str] = None,
    exchange: Optional[str] = None,
    sector: Optional[str] = None,
    industry: Optional[str] = None,
    market_cap: Optional[float] = None,
    shares_outstanding: Optional[float] = None,
    latest_price: Optional[float] = None,
    latest_price_ts: Optional[str] = None,
    raw_info: Optional[Dict] = None,
    fifty_two_week_high: Optional[float] = None,
    fifty_two_week_low: Optional[float] = None,
    pe_ratio: Optional[float] = None,
    forward_pe: Optional[float] = None,
    avg_volume: Optional[float] = None,
    beta: Optional[float] = None,
    dividend_yield: Optional[float] = None,
    db_path: Optional[str] = None
) -> int:
    """
    Insert or update a stock row. Returns stock_id.
    raw_info should be a dict (will be JSON-serialized).
    """
    with contextlib.closing(get_connection(db_path)) as conn:
        with conn:
            cur = conn.cursor()
            cur.execute("SELECT stock_id FROM stocks WHERE symbol = ?", (symbol,))
            row = cur.fetchone()
            now = datetime.datetime.now(datetime.timezone.utc).isoformat()
            raw_json = json.dumps(raw_info) if raw_info is not None else None

            if row:
                stock_id = row["stock_id"]
                cur.execute(
                    """
                    UPDATE stocks
                    SET name = ?, exchange = ?, sector = ?, industry = ?,
                        market_cap = ?, shares_outstanding = ?, latest_price = ?, latest_price_ts = ?,
                        fifty_two_week_high = ?, fifty_two_week_low = ?, pe_ratio = ?, forward_pe = ?,
                        avg_volume = ?, beta = ?, dividend_yield = ?, raw_info_json = ?, updated_at = ?
                    WHERE stock_id = ?
                    """,
                    (
                        name, exchange, sector, industry,
                        market_cap, shares_outstanding, latest_price, latest_price_ts,
                        fifty_two_week_high, fifty_two_week_low, pe_ratio, forward_pe,
                        avg_volume, beta, dividend_yield, raw_json, now, stock_id
                    )
                )
            else:
                cur.execute(
                    """
                    INSERT INTO stocks(
                        symbol, name, exchange, sector, industry,
                        market_cap, shares_outstanding, latest_price, latest_price_ts,
                        fifty_two_week_high, fifty_two_week_low, pe_ratio, forward_pe,
                        avg_volume, beta, dividend_yield, raw_info_json, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        symbol, name, exchange, sector, industry,
                        market_cap, shares_outstanding, latest_price, latest_price_ts,
                        fifty_two_week_high, fifty_two_week_low, pe_ratio, forward_pe,
                        avg_volume, beta, dividend_yield, raw_json, now, now
                    )
                )
                stock_id = cur.lastrowid
            return int(stock_id)


def bulk_insert_price_series(stock_id: int, rows: List[Dict[str, Any]], db_path: Optional[str] = None) -> int:
    """
    Insert or replace OHLCV rows for a stock.
    'rows' should be an iterable of dicts with keys:
      'dt','open','high','low','close','adj_close','volume'
    Returns number of rows inserted.
    """
    if not rows:
        return 0
    to_insert = []
    for r in rows:
        dt = r.get("dt") or r.get("date") or r.get("timestamp")
        to_insert.append((
            stock_id,
            dt,
            r.get("open"),
            r.get("high"),
            r.get("low"),
            r.get("close"),
            r.get("adj_close") if r.get("adj_close") is not None else r.get("adjusted_close"),
            r.get("volume")
        ))
    with contextlib.closing(get_connection(db_path)) as conn:
        with conn:
            cur = conn.cursor()
            cur.executemany(
                """
                INSERT OR REPLACE INTO price_series
                (stock_id, dt, open, high, low, close, adj_close, volume)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                to_insert
            )
            return cur.rowcount


def bulk_insert_indicators(stock_id: int, rows: List[Dict[str, Any]], db_path: Optional[str] = None) -> int:
    """
    Insert or replace indicator rows for a stock.
    Each row dict should contain at least 'dt' and optionally indicator fields.
    """
    if not rows:
        return 0
    to_insert = []
    for r in rows:
        dt = r.get("dt") or r.get("date") or r.get("timestamp")
        raw_json = json.dumps(r)
        to_insert.append((
            stock_id,
            dt,
            r.get("rsi_14"),
            r.get("macd"),
            r.get("macd_signal"),
            r.get("ema_short"),
            r.get("ema_long"),
            r.get("atr"),
            r.get("mfi"),
            r.get("bollinger_upper"),
            r.get("bollinger_lower"),
            raw_json
        ))
    with contextlib.closing(get_connection(db_path)) as conn:
        with conn:
            cur = conn.cursor()
            cur.executemany(
                """
                INSERT OR REPLACE INTO indicators
                (stock_id, dt, rsi_14, macd, macd_signal, ema_short, ema_long, atr, mfi, bollinger_upper, bollinger_lower, raw_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                to_insert
            )
            return cur.rowcount


def insert_analysis_result(
    stock_id: int,
    run_ts: Optional[str],
    score: Optional[float],
    summary: Optional[Dict] = None,
    explanations: Optional[Dict] = None,
    candlestick: Optional[Dict] = None,
    rsi_fig: Optional[Dict] = None,
    intraday: Optional[Dict] = None,
    db_path: Optional[str] = None
) -> int:
    run_ts_val = run_ts or datetime.datetime.now(datetime.timezone.utc).isoformat()
    with contextlib.closing(get_connection(db_path)) as conn:
        with conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO analysis_results
                (stock_id, run_ts, score, summary_json, explanations_json, candlestick_json, rsi_fig_json, intraday_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    stock_id,
                    run_ts_val,
                    score,
                    json.dumps(summary) if summary is not None else None,
                    json.dumps(explanations) if explanations is not None else None,
                    json.dumps(candlestick) if candlestick is not None else None,
                    json.dumps(rsi_fig) if rsi_fig is not None else None,
                    json.dumps(intraday) if intraday is not None else None
                )
            )
            return int(cur.lastrowid)


def create_favorites_list(name: str, description: Optional[str] = None, is_default: bool = False, db_path: Optional[str] = None) -> int:
    with contextlib.closing(get_connection(db_path)) as conn:
        with conn:
            cur = conn.cursor()
            cur.execute("INSERT INTO favorites_lists (name, description, is_default) VALUES (?, ?, ?)",
                        (name, description, 1 if is_default else 0))
            return int(cur.lastrowid)


def get_favorite_lists(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    with contextlib.closing(get_connection(db_path)) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM favorites_lists ORDER BY created_at DESC")
        return [dict(r) for r in cur.fetchall()]


def add_to_favorites(list_id: int, stock_id: int, snapshot_analysis_id: Optional[int] = None, note: Optional[str] = None, db_path: Optional[str] = None) -> int:
    with contextlib.closing(get_connection(db_path)) as conn:
        with conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO favorites_items (list_id, stock_id, added_at, note, snapshot_analysis_id) VALUES (?, ?, ?, ?, ?)",
                (list_id, stock_id, datetime.datetime.now(datetime.timezone.utc).isoformat(), note, snapshot_analysis_id)
            )
            return int(cur.lastrowid)


def get_favorites_for_list(list_id: int, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    with contextlib.closing(get_connection(db_path)) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT fi.id as fav_item_id, s.stock_id, s.symbol, s.name, s.latest_price, s.latest_price_ts,
                   s.fifty_two_week_high, s.fifty_two_week_low, s.pe_ratio, s.avg_volume,
                   ar.score as ai_score, ar.run_ts as analysis_ts, fi.added_at
            FROM favorites_items fi
            JOIN stocks s ON fi.stock_id = s.stock_id
            LEFT JOIN analysis_results ar ON fi.snapshot_analysis_id = ar.id
            WHERE fi.list_id = ?
            ORDER BY fi.added_at DESC
            """,
            (list_id,)
        )
        return [dict(r) for r in cur.fetchall()]


def get_previous_close_price(stock_id):
    with contextlib.closing(get_connection()) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT close FROM price_series WHERE stock_id = ? ORDER BY dt DESC LIMIT 2", (stock_id,))
        closes = cur.fetchall()
        if not closes or len(closes) < 2:
            return None
        return closes[1][0]


def get_latest_financials(stock_id):
    """Get the most recent financial data for a stock"""
    with contextlib.closing(get_connection()) as conn:
        cur = conn.cursor()
        cur.execute(
            """SELECT * FROM financials 
               WHERE stock_id = ? 
               ORDER BY reported_date DESC LIMIT 1""",
            (stock_id,)
        )
        row = cur.fetchone()
        return dict(row) if row else {}


def get_financial_metrics(stock_id):
    """Get key financial metrics including ROE calculation"""
    with contextlib.closing(get_connection()) as conn:
        cur = conn.cursor()
        cur.execute(
            """SELECT eps, net_income, total_equity, revenue 
               FROM financials 
               WHERE stock_id = ? AND eps IS NOT NULL 
               ORDER BY reported_date DESC LIMIT 1""",
            (stock_id,)
        )
        row = cur.fetchone()

    if not row:
        return {'eps': None, 'roe': None}

    eps = row[0]
    net_income = row[1]
    total_equity = row[2]

    # Calculate ROE
    roe = None
    if net_income is not None and total_equity is not None and total_equity != 0:
        try:
            roe = (float(net_income) / float(total_equity)) * 100
        except (ValueError, ZeroDivisionError):
            roe = None

    return {
        'eps': eps,
        'roe': roe,
        'net_income': net_income,
        'total_equity': total_equity
    }


def get_stock_by_symbol(symbol):
    with contextlib.closing(get_connection()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM stocks WHERE symbol = ?", (symbol,))
        row = cur.fetchone()
        return dict(row) if row else {}


def get_latest_volume(stock_id):
    """Get the most recent volume for a stock with better error handling"""
    queries = [
        """SELECT volume FROM price_series 
           WHERE stock_id = ? AND volume IS NOT NULL AND volume > 0 
           ORDER BY dt DESC LIMIT 1""",
        """SELECT volume FROM price_series 
           WHERE stock_id = ? AND volume IS NOT NULL 
           ORDER BY dt DESC LIMIT 1""",
        """SELECT volume FROM price_series 
           WHERE stock_id = ? 
           ORDER BY dt DESC LIMIT 1"""
    ]
    with contextlib.closing(get_connection()) as conn:
        cur = conn.cursor()
        for query in queries:
            cur.execute(query, (stock_id,))
            row = cur.fetchone()
            if row and row[0] is not None:
                return row[0]
    return None


def get_30day_avg_volume(stock_id):
    """Get 30-day average volume for a stock"""
    with contextlib.closing(get_connection()) as conn:
        cur = conn.cursor()
        cur.execute(
            """SELECT AVG(volume) FROM (
                   SELECT volume FROM price_series 
                   WHERE stock_id = ? AND volume IS NOT NULL 
                   ORDER BY dt DESC LIMIT 30
               )""",
            (stock_id,)
        )
        row = cur.fetchone()
        return row[0] if row and row[0] is not None else None


def insert_financial_row(fin_dict):
    with contextlib.closing(get_connection()) as conn:
        with conn:
            conn.execute(
                """
                INSERT INTO financials (stock_id, period_label, period_type, eps, net_income, total_equity, revenue, raw_json, reported_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fin_dict["stock_id"], fin_dict["period_label"], fin_dict["period_type"],
                    fin_dict["eps"], fin_dict["net_income"], fin_dict["total_equity"],
                    fin_dict["revenue"], fin_dict["raw_json"], fin_dict["reported_date"]
                )
            )


def _insert_financial_row_full(fin_dict):
    with contextlib.closing(get_connection()) as conn:
        with conn:
            conn.execute("""
                INSERT OR REPLACE INTO financials (
                    stock_id, period_label, period_type, revenue, net_income, eps,
                    operating_cash_flow, free_cash_flow, total_assets, total_equity, total_debt,
                    raw_json, reported_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                fin_dict["stock_id"], fin_dict["period_label"], fin_dict["period_type"],
                fin_dict.get("revenue"), fin_dict.get("net_income"), fin_dict.get("eps"),
                fin_dict.get("operating_cash_flow"), fin_dict.get("free_cash_flow"),
                fin_dict.get("total_assets"), fin_dict.get("total_equity"), fin_dict.get("total_debt"),
                fin_dict.get("raw_json"), fin_dict.get("reported_date"),
            ))




def _safe_num(value):
    """Convert value to float, return None if invalid"""
    if value is None:
        return None
    try:
        if isinstance(value, (int, float)) and not (isinstance(value, float) and (value != value or value == float('inf') or value == float('-inf'))):  # Check for NaN and inf
            return float(value)
        return None
    except (ValueError, TypeError, OverflowError):
        return None
