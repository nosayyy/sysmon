import time

try:
    from .db import get_connection, init_db
except ImportError:
    from db import get_connection, init_db

def get_or_create_category(conn, name: str) -> int:
    conn.execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (name,))
    return conn.execute("SELECT id FROM categories WHERE name = ?", (name,)).fetchone()[0]

def get_or_create_series(conn, cat_id: int, metric: str, tags: str, unit: str) -> int:
    conn.execute(
        "INSERT OR IGNORE INTO series (category_id, metric_name, tags, unit) VALUES (?, ?, ?, ?)",
        (cat_id, metric, tags, unit)
    )
    return conn.execute(
        "SELECT id FROM series WHERE category_id=? AND metric_name=? AND tags=?",
        (cat_id, metric, tags)
    ).fetchone()[0]

def transform_row(source: str, key: str, val: float):
    if source == "proc_meminfo":
        return "memory", key.lower(), round(val / 1024.0, 2), "MB"
    elif source == "sys_cpufreq":
        return "cpu", "frequency", round(val / 1000.0, 1), "MHz"
    elif source == "sys_hwmon":
        return "thermal", "temperature", round(val / 1000.0, 1), "C"
    return "other", key, val, ""

def check_anomaly(conn, ts: int, series_id: int, category: str, metric: str, tags: str, val: float):
    if category == "thermal" and val >= 85.0:
        sev = "CRITICAL" if val >= 95.0 else "WARNING"
        msg = f"High temperature ({tags}): {val}°C"
        conn.execute(
            "INSERT INTO anomalies (ts, series_id, severity, message, val) VALUES (?, ?, ?, ?, ?)",
            (ts, series_id, sev, msg, val)
        )
    elif category == "memory" and metric == "memavailable" and val <= 512.0:
        msg = f"Мало доступной RAM: осталось {val} MB"
        conn.execute(
            "INSERT INTO anomalies (ts, series_id, severity, message, val) VALUES (?, ?, ?, ?, ?)",
            (ts, series_id, "WARNING", msg, val)
        )

def process_rotation():
    conn = get_connection()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        row = conn.execute("SELECT MAX(id) FROM raw_metrics").fetchone()
        max_id = row[0]
        if not max_id:
            conn.commit()
            return 0

        raw_rows = conn.execute(
            "SELECT ts, source, raw_key, raw_tags, raw_val FROM raw_metrics WHERE id <= ?",
            (max_id,)
        ).fetchall()

        archive_batch = []
        for ts, source, raw_key, raw_tags, raw_val in raw_rows:
            cat_name, metric_name, clean_val, unit = transform_row(source, raw_key, raw_val)
            cat_id = get_or_create_category(conn, cat_name)
            series_id = get_or_create_series(conn, cat_id, metric_name, raw_tags, unit)
            
            archive_batch.append((series_id, ts, clean_val))
            check_anomaly(conn, ts, series_id, cat_name, metric_name, raw_tags, clean_val)

        conn.executemany(
            "INSERT OR REPLACE INTO archive_metrics (series_id, ts, val) VALUES (?, ?, ?)",
            archive_batch
        )
        conn.execute("DELETE FROM raw_metrics WHERE id <= ?", (max_id,))
        conn.commit()
        conn.execute("PRAGMA incremental_vacuum(100);")
        return len(raw_rows)
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def run_rotator(interval: int = 10):
    init_db()
    try:
        while True:
            count = process_rotation()
            if count > 0:
                print(f"[Rotator] Archived and purged from buffer: {count} records")
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n[Rotator] exit.")

if __name__ == "__main__":
    run_rotator()
