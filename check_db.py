"""Verifies the Supabase connection and creates the tables.

Run:  python check_db.py
"""
import db

print("Connecting to Supabase...")
conn = db.connect()  # also creates the tables if they don't exist

with conn.cursor() as cur:
    cur.execute("SELECT version()")
    version = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM reels")
    reels = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM metrics")
    metrics = cur.fetchone()[0]

print("Connected!")
print(f"  Postgres: {version.split(',')[0]}")
print(f"  Tables ready — reels: {reels} rows, metrics: {metrics} rows")
print("\nNext: python collect_metrics.py  (pulls your reels into the cloud DB)")
conn.close()
