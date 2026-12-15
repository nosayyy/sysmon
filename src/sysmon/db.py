import sqlite3
from pathlib import Path

DB_PATH = str(Path(__file__).resolve().parent.parent.parent / "sysmon.db")
SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts INTEGER NOT NULL,
    source TEXT NOT NULL,
    raw_key TEXT NOT NULL,
    raw_tags TEXT DEFAULT '{}',
    raw_val REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_raw_ts ON raw_metrics(ts);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS series (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    metric_name TEXT NOT NULL,
    tags TEXT NOT NULL DEFAULT '{}',
    unit TEXT DEFAULT '',
    UNIQUE(category_id, metric_name, tags)
);

CREATE TABLE IF NOT EXISTS archive_metrics (
    series_id INTEGER NOT NULL,
    ts INTEGER NOT NULL,
    val REAL NOT NULL,
    PRIMARY KEY (series_id, ts)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS anomalies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts INTEGER NOT NULL,
    series_id INTEGER REFERENCES series(id),
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    val REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_anomalies_ts ON anomalies(ts DESC);
"""

def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15.0)
    conn.execute("PRAGMA auto_vacuum = INCREMENTAL;")
    conn.executescript("""
        PRAGMA journal_mode = WAL;
        PRAGMA synchronous = NORMAL;
        PRAGMA temp_store = MEMORY;
        PRAGMA foreign_keys = ON;
    """)
    return conn

def init_db():
    with get_connection() as conn:
        conn.executescript(SCHEMA)

if __name__ == "__main__":
    init_db()
    print(f"DB {DB_PATH} INIT")
