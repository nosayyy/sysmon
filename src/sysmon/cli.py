import argparse
import time
from datetime import datetime

try:
    from .db import get_connection, init_db
except ImportError:
    from db import get_connection, init_db

SPARK_CHARS = " ▂▃▄▅▆▇█"

def draw_sparkline(values: list[float]) -> str:
    if not values:
        return ""
    min_v, max_v = min(values), max(values)
    span = max_v - min_v
    if span == 0:
        return SPARK_CHARS[4] * len(values)
    
    res = []
    for v in values:
        idx = int(((v - min_v) / span) * (len(SPARK_CHARS) - 1))
        res.append(SPARK_CHARS[idx])
    return "".join(res)

def cmd_list():
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT s.id, c.name, s.metric_name, s.tags, s.unit
            FROM series s
            JOIN categories c ON s.category_id = c.id
            ORDER BY c.name, s.metric_name, s.id
        """).fetchall()
        
        if not rows:
            print("No metrics available yet. Run collector.py and rotator.py first.")
            return

        print(f"{'ID':<4} | {'Category':<10} | {'Metric':<15} | {'Unit':<4} | {'Tags'}")
        print("-" * 65)
        for sid, cat, name, tags, unit in rows:
            print(f"{sid:<4} | {cat:<10} | {name:<15} | {unit:<4} | {tags}")

def cmd_graph(series_id: int, minutes: int):
    since_ts = int(time.time()) - (minutes * 60)
    with get_connection() as conn:
        meta = conn.execute("""
            SELECT c.name, s.metric_name, s.tags, s.unit
            FROM series s JOIN categories c ON s.category_id = c.id
            WHERE s.id = ?
        """, (series_id,)).fetchone()
        
        if not meta:
            print(f"Series with ID={series_id} not found.")
            return

        rows = conn.execute("""
            SELECT ts, val FROM archive_metrics
            WHERE series_id = ? AND ts >= ?
            ORDER BY ts ASC
        """, (series_id, since_ts)).fetchall()

        if not rows:
            print("No data for the specified period (wait for rotator.py to process raw data).")
            return

        step = max(1, len(rows) // 60)
        sampled = [rows[i][1] for i in range(0, len(rows), step)]
        
        cat, name, tags, unit = meta
        print(f"\n[{cat}] {name} {tags} (last {minutes} min)")
        print(f"Min: {min(sampled)} {unit} | Max: {max(sampled)} {unit} | Last: {sampled[-1]} {unit}")
        print(f"Graph: [{draw_sparkline(sampled)}]\n")

def cmd_anomalies(limit: int = 10):
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT ts, severity, message FROM anomalies
            ORDER BY ts DESC LIMIT ?
        """, (limit,)).fetchall()
        
        if not rows:
            print("No anomalies recorded.")
            return

        print("\nRecent anomalies:")
        for ts, sev, msg in rows:
            dt = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
            print(f"[{dt}] [{sev}] {msg}")

def main():
    init_db()
    parser = argparse.ArgumentParser(description="sysmon — CLI system metrics viewer")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="List all collected metrics and their IDs")
    
    p_graph = sub.add_parser("graph", help="Render an ASCII graph for a metric ID")
    p_graph.add_argument("id", type=int, help="Metric ID from the list command")
    p_graph.add_argument("-m", "--minutes", type=int, default=15, help="Time window in minutes (default: 15)")

    sub.add_parser("alerts", help="Show anomaly log")

    args = parser.parse_args()
    if args.command == "list":
        cmd_list()
    elif args.command == "graph":
        cmd_graph(args.id, args.minutes)
    elif args.command == "alerts":
        cmd_anomalies()

if __name__ == "__main__":
    main()
