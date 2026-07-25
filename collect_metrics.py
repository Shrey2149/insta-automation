"""Phase 1 deliverable: pull every reel + its performance into the database.

Run:  python collect_metrics.py

Each run adds a fresh snapshot per reel, so history accumulates —
this is the raw material the learning system (Phase 2) reads.
"""
import db
import instagram


def fmt_watch(ms) -> str:
    return f"{ms / 1000:.1f}s" if ms else "  —  "


def main() -> None:
    conn = db.connect()

    print("Fetching your posts from Instagram...")
    media = instagram.get_all_media()
    reels = [m for m in media if m.get("media_product_type") == "REELS"]
    print(f"Found {len(media)} posts, of which {len(reels)} are reels.\n")

    if not reels:
        print("No reels yet — that's fine. The database is ready; once reels")
        print("exist (posted by you or by this machine), rerun this script.")
        return

    for i, reel in enumerate(reels, 1):
        db.upsert_reel(conn, reel)
        insights = instagram.get_reel_insights(reel["id"])
        db.insert_snapshot(conn, reel["id"], insights)
        caption = (reel.get("caption") or "(no caption)").split("\n")[0][:40]
        print(f"  [{i}/{len(reels)}] {caption!r}  "
              f"views={insights.get('views', '—')}  "
              f"avg watch={fmt_watch(insights.get('ig_reels_avg_watch_time'))}")
    conn.commit()

    # ------------------------------------------------ leaderboard
    rows = db.latest_snapshots(conn)
    rows.sort(key=lambda r: r["avg_watch_time_ms"] or 0, reverse=True)

    print("\n=== Your reels, ranked by average watch time (skip-rate signal) ===\n")
    print(f"{'avg watch':>10}  {'views':>8}  {'reach':>8}  {'saves':>6}  caption")
    print("-" * 78)
    for r in rows:
        caption = (r["caption"] or "(no caption)").split("\n")[0][:36]
        print(f"{fmt_watch(r['avg_watch_time_ms']):>10}  "
              f"{r['views'] or 0:>8}  {r['reach'] or 0:>8}  "
              f"{r['saved'] or 0:>6}  {caption}")

    print(f"\nSaved to {db.location()} — every run adds a new snapshot.")
    print("Phase 1 complete. Next up (Phase 2): the AI reads this and writes lessons.")


if __name__ == "__main__":
    main()
