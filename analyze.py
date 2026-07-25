"""Phase 2: the AI reads your reels and writes the lessons file.

Run:  python analyze.py

Pulls every reel's latest metrics from Supabase, hands them to Gemini with the
right context, and writes lessons.md — the accumulated wisdom that will later
steer what reels get made.
"""
import db
import gemini
from config import LESSONS_PATH

BUSINESS_CONTEXT = """\
The account is @mysterymansion.in — a real-life immersive MURDER-MYSTERY /
detective staycation experience business in the Delhi-NCR area (Gurugram,
Noida, Greater Noida). Customers book the mansion for overnight group stays
and solve a themed mystery. Common angles: group/party bookings, birthdays,
bachelor/bachelorette celebrations, thriller/detective theme, "unique things
to do", staycation/Airbnb-style getaway.
"""

METRIC_NOTES = """\
How to read the numbers:
- avg_watch_s = average seconds a viewer watched. This is the single most
  important signal — it is our proxy for retention / low skip-rate. Higher is
  better. (We do NOT have each reel's duration for these historical posts, so
  judge watch time in absolute seconds and RELATIVE to other reels, not as a %.)
- views / reach = how far it spread.
- saves and shares are weighted most heavily by Instagram's algorithm; treat a
  reel with saves/shares as a stronger win than likes alone.
- engagement_rate% = total interactions / reach * 100.
"""


def build_table(rows: list[dict]) -> str:
    rows = sorted(rows, key=lambda r: r["avg_watch_time_ms"] or 0, reverse=True)
    header = f"{'avg_watch_s':>11} | {'views':>6} | {'reach':>6} | {'saves':>5} | {'shares':>6} | {'eng%':>5} | caption"
    lines = [header, "-" * len(header)]
    for r in rows:
        watch = (r["avg_watch_time_ms"] or 0) / 1000
        reach = r["reach"] or 0
        inter = r["total_interactions"] or 0
        er = (inter / reach * 100) if reach else 0
        caption = (r["caption"] or "(no caption)").replace("\n", " ").strip()[:70]
        lines.append(
            f"{watch:>11.1f} | {r['views'] or 0:>6} | {reach:>6} | "
            f"{r['saved'] or 0:>5} | {r['shares'] or 0:>6} | {er:>5.1f} | {caption}"
        )
    return "\n".join(lines)


PROMPT = """\
You are a sharp, evidence-driven short-form video strategist analyzing one
Instagram account's own reel performance. Be concrete and honest — this is a
small dataset, so call out where a pattern is strong vs. just a hunch, and
never invent generic "post consistently" advice.

{business}

{metrics}

Here are all {n} reels, sorted by average watch time (best hooks first):

{table}

Write a file called lessons.md with these sections:

## What's working
Patterns in the TOP reels — topics, hook styles, angles, caption approaches —
that correlate with higher watch time and saves/shares. Quote specific reels as
evidence. For each pattern give a rough confidence: (strong / medium / hunch)
based on how many reels support it.

## What's hurting
Patterns in the BOTTOM reels. If you see the SAME caption/hook repeated across
many low-watch reels, call that out explicitly as a mistake to stop repeating.

## Rules for the next reel
5-8 short, specific, actionable rules the reel-generator should follow next
time, each tied to evidence above. These are the rules a machine will read to
decide what to make — make them concrete (topic angles, hook style, ideal
length feel, caption/CTA style), not vague.

## Confidence & caveats
One short paragraph on how much to trust this given the sample size, and what
to watch as more reels get posted.

Output ONLY the markdown content of lessons.md. No preamble.
"""


def main() -> None:
    conn = db.connect()
    rows = db.latest_snapshots(conn)
    conn.close()

    if not rows:
        raise SystemExit("No reels in the database yet — run collect_metrics.py first.")

    table = build_table(rows)
    prompt = PROMPT.format(
        business=BUSINESS_CONTEXT, metrics=METRIC_NOTES,
        n=len(rows), table=table,
    )

    print(f"Analyzing {len(rows)} reels with Gemini...\n")
    lessons = gemini.generate(
        prompt,
        system="You are a precise social-media analyst. Evidence over platitudes.",
        temperature=0.4,
    )

    LESSONS_PATH.write_text(lessons + "\n")
    print(lessons)
    print(f"\n--- Saved to {LESSONS_PATH.name} ---")
    print("This file is your system's memory. Phase 3 (the reel-generator) reads it.")


if __name__ == "__main__":
    main()
