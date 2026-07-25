"""The system's memory — now a Supabase (cloud Postgres) database.

Same two-table idea as before, just hosted in the cloud instead of a local file:
  reels    -> one row per reel: WHAT it is (and later, the recipe we tried)
  metrics  -> snapshots over time: HOW it performed (24h, 72h, whenever we look)

Joining them is what makes learning possible.

The connection string lives in SUPABASE_DB_URL in .env (see SUPABASE.md).
Every other script (instagram.py, collect_metrics.py) is unchanged — they only
ever call the functions below, so swapping SQLite -> Postgres touched one file.
"""
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime, timezone

from config import SUPABASE_DB_URL

SCHEMA = """
CREATE TABLE IF NOT EXISTS reels (
    id                 TEXT PRIMARY KEY,      -- Instagram media id
    caption            TEXT,
    media_product_type TEXT,                  -- REELS / FEED / ...
    permalink          TEXT,
    posted_at          TEXT,                  -- ISO timestamp from Instagram
    duration_s         REAL,                  -- known for reels WE generate; NULL for old ones
    attributes_json    TEXT,                  -- the recipe (hook type, style...) for generated reels
    first_seen_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS metrics (
    id                  BIGSERIAL PRIMARY KEY,
    reel_id             TEXT NOT NULL REFERENCES reels(id),
    collected_at        TEXT NOT NULL,
    views               INTEGER,
    reach               INTEGER,
    likes               INTEGER,
    comments            INTEGER,
    shares              INTEGER,
    saved               INTEGER,
    total_interactions  INTEGER,
    avg_watch_time_ms   BIGINT,               -- our skip-rate signal lives here
    total_watch_time_ms BIGINT
);

CREATE INDEX IF NOT EXISTS idx_metrics_reel ON metrics(reel_id, collected_at);
"""


def connect() -> "psycopg2.extensions.connection":
    if not SUPABASE_DB_URL:
        raise SystemExit(
            "Missing SUPABASE_DB_URL in .env — see SUPABASE.md for how to get it."
        )
    conn = psycopg2.connect(SUPABASE_DB_URL)
    with conn.cursor() as cur:
        cur.execute(SCHEMA)  # psycopg2 runs the whole multi-statement schema at once
    conn.commit()
    return conn


def location() -> str:
    return "Supabase (cloud Postgres)"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def upsert_reel(conn, media: dict) -> None:
    """Insert a reel we haven't seen; update caption/permalink if we have."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO reels (id, caption, media_product_type, permalink, posted_at, first_seen_at)
            VALUES (%(id)s, %(caption)s, %(mpt)s, %(permalink)s, %(timestamp)s, %(first_seen)s)
            ON CONFLICT (id) DO UPDATE SET
                caption = EXCLUDED.caption,
                permalink = EXCLUDED.permalink
            """,
            {
                "id": media["id"],
                "caption": media.get("caption", ""),
                "mpt": media.get("media_product_type", ""),
                "permalink": media.get("permalink", ""),
                "timestamp": media.get("timestamp", ""),
                "first_seen": now_iso(),
            },
        )


def insert_snapshot(conn, reel_id: str, insights: dict) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO metrics (reel_id, collected_at, views, reach, likes, comments,
                                 shares, saved, total_interactions,
                                 avg_watch_time_ms, total_watch_time_ms)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                reel_id,
                now_iso(),
                insights.get("views"),
                insights.get("reach"),
                insights.get("likes"),
                insights.get("comments"),
                insights.get("shares"),
                insights.get("saved"),
                insights.get("total_interactions"),
                insights.get("ig_reels_avg_watch_time"),
                insights.get("ig_reels_video_view_total_time"),
            ),
        )


def latest_snapshots(conn) -> list[dict]:
    """Each reel with its most recent metrics — the leaderboard query."""
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT r.id, r.caption, r.posted_at, r.permalink, m.*
            FROM reels r
            JOIN metrics m ON m.reel_id = r.id
            WHERE m.collected_at = (
                SELECT MAX(collected_at) FROM metrics WHERE reel_id = r.id
            )
            ORDER BY r.posted_at DESC
            """
        )
        return cur.fetchall()
