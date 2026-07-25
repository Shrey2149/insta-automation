"""Phase 3: turn lessons + history into a full reel plan — as text, no video yet.

Run:  python make_package.py

Two steps, mirroring the real architecture:
  1. STRATEGIST — reads lessons.md + recent performance, decides the next reel's
     concept and the ONE thing to experiment with (one-variable discipline).
  2. CREATIVE   — expands that brief into a complete package: voiceover script,
     on-screen hook, stock-footage search queries, caption, hashtags.

Saves the package to packages/ as JSON and prints it for you to judge.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import db
import gemini
from config import LESSONS_PATH, PROJECT_DIR

PACKAGES_DIR = PROJECT_DIR / "packages"
PACKAGES_DIR.mkdir(exist_ok=True)

BUSINESS = """\
@mysterymansion.in — a real-life immersive MURDER-MYSTERY / detective staycation
in Delhi-NCR (Gurugram, Noida, Greater Noida). Groups book the mansion for an
overnight stay and solve a themed mystery. Angles: group/party bookings,
birthdays, bachelor/bachelorette, thriller theme, unique things to do, weekend
getaways. The video style is atmospheric stock B-ROLL + voiceover + on-screen
captions (no one talks to camera — it must work as stock footage + narration).
"""

# ---- Step 1: STRATEGIST ----------------------------------------------------

BRIEF_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "topic": {"type": "STRING"},
        "occasion_anchor": {"type": "STRING"},
        "hook_style": {"type": "STRING"},
        "angle": {"type": "STRING"},
        "target_length_s": {"type": "INTEGER"},
        "experiment": {"type": "STRING"},
        "rationale": {"type": "STRING"},
    },
    "required": ["topic", "occasion_anchor", "hook_style", "angle",
                 "target_length_s", "experiment", "rationale"],
}

BRIEF_PROMPT = """\
{business}

Here are the current LESSONS learned from this account's own performance
(follow them — they are evidence-based):

{lessons}

Recent reels (best and worst by average watch time) for fresh context:
{history}

Decide the concept for the NEXT reel. Obey the lessons — especially: anchor to
an occasion, never reuse the blacklisted "unthinkable staycation" hook, make it
shareable to a group organizer, and lead with something concrete (group size,
location, or occasion).

Also pick ONE thing to deliberately EXPERIMENT with this time (e.g. a hook
style, a length, a CTA phrasing) so we can learn cleanly — change only that one
variable from what's already working.

Keep target_length_s between 18 and 30. Return the brief.
"""


def strategist(lessons: str, history: str) -> dict:
    return gemini.generate_json(
        BRIEF_PROMPT.format(business=BUSINESS, lessons=lessons, history=history),
        schema=BRIEF_SCHEMA,
        system="You are a disciplined short-form video strategist. Evidence over vibes.",
        temperature=0.6,
    )


# ---- Step 2: CREATIVE ------------------------------------------------------

PACKAGE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "hook_text": {"type": "STRING"},
        "voiceover_script": {"type": "STRING"},
        "scenes": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "scene_number": {"type": "INTEGER"},
                    "search_query": {"type": "STRING"},
                    "on_screen_text": {"type": "STRING"},
                    "duration_s": {"type": "NUMBER"},
                },
                "required": ["scene_number", "search_query", "on_screen_text", "duration_s"],
            },
        },
        "caption": {"type": "STRING"},
        "hashtags": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["hook_text", "voiceover_script", "scenes", "caption", "hashtags"],
}

PACKAGE_PROMPT = """\
{business}

Concept brief to execute:
{brief}

Produce the complete reel package.

Requirements:
- hook_text: bold on-screen text for the first ~1.5 seconds. Must grab a scroller
  instantly and reflect the occasion/angle. Short (max ~7 words).
- voiceover_script: natural, punchy narration for the whole reel, timed to about
  {length} seconds when spoken (roughly {words} words). Conversational, builds
  intrigue, ends with a clear share-oriented CTA. No stage directions, just the
  words to be spoken.
- scenes: 4-6 scenes covering the reel start to finish. For each, a STOCK-FOOTAGE
  search_query. THIS IS CRITICAL FOR THE LOOK — follow these rules:
    * Every query must fit ONE cohesive dark, cinematic, mysterious mood so the
      whole reel feels like a single film — candlelight, shadows, dim interiors,
      rain on glass, fog, vintage objects, old keys/letters, magnifying glass,
      clues on a desk, a lantern in a corridor, hooded/silhouetted figures,
      moody close-ups of hands. Think "murder mystery thriller", not bright/generic.
    * Use footage that ACTUALLY EXISTS in free stock libraries: prefer evocative
      OBJECTS and MOODS (e.g. "candle flame flickering dark room close up",
      "old letter and magnifying glass on wooden desk", "dark empty vintage
      hallway lamp", "rain on window night moody") over literal impossible-to-find
      scenes like "people playing a murder mystery game".
    * Keep each query 4-8 words, concrete and visual. Avoid bright pool parties,
      corporate offices, or anything that clashes with a suspenseful brand.
  Give each scene an on_screen_text caption phrase and a duration_s. Durations
  should sum to about {length} seconds.
- caption: the Instagram caption — hook line + value + a share CTA + booking nudge.
- hashtags: 8-15 relevant hashtags (mix of niche + local + occasion).

Return the package.
"""


def creative(brief: dict) -> dict:
    length = brief["target_length_s"]
    words = int(length * 2.4)  # ~2.4 spoken words/sec
    return gemini.generate_json(
        PACKAGE_PROMPT.format(
            business=BUSINESS, brief=json.dumps(brief, indent=2),
            length=length, words=words,
        ),
        schema=PACKAGE_SCHEMA,
        system="You are a top short-form creative director. Make scroll-stopping, specific reels.",
        temperature=0.8,
    )


# ---- history for the strategist --------------------------------------------

def recent_history() -> str:
    conn = db.connect()
    rows = db.latest_snapshots(conn)
    conn.close()
    rows.sort(key=lambda r: r["avg_watch_time_ms"] or 0, reverse=True)
    def fmt(r):
        w = (r["avg_watch_time_ms"] or 0) / 1000
        cap = (r["caption"] or "(no caption)").replace("\n", " ")[:60]
        return f"  {w:4.1f}s watch | {r['saved'] or 0} saves | {cap}"
    top = "\n".join(fmt(r) for r in rows[:6])
    bottom = "\n".join(fmt(r) for r in rows[-4:])
    return f"TOP:\n{top}\n\nWORST:\n{bottom}"


# ---- pretty print ----------------------------------------------------------

def show(brief: dict, pkg: dict) -> None:
    print("\n" + "=" * 70)
    print("STRATEGIST'S BRIEF")
    print("=" * 70)
    for k, v in brief.items():
        print(f"  {k:16}: {v}")

    print("\n" + "=" * 70)
    print("CREATIVE PACKAGE")
    print("=" * 70)
    print(f"\n  HOOK (on screen): {pkg['hook_text']!r}\n")
    print("  VOICEOVER SCRIPT:")
    print("   ", pkg["voiceover_script"].replace("\n", "\n    "))
    print("\n  SCENES (stock-footage searches):")
    for s in pkg["scenes"]:
        print(f"    {s['scene_number']}. ({s['duration_s']}s) search: {s['search_query']!r}")
        print(f"        on-screen: {s['on_screen_text']!r}")
    print("\n  CAPTION:")
    print("   ", pkg["caption"].replace("\n", "\n    "))
    print("\n  HASHTAGS:", " ".join(pkg["hashtags"]))


def main() -> None:
    if not LESSONS_PATH.exists():
        raise SystemExit("No lessons.md yet — run analyze.py first.")
    lessons = LESSONS_PATH.read_text()
    history = recent_history()

    print("Step 1/2 — Strategist deciding the concept...")
    brief = strategist(lessons, history)

    print("Step 2/2 — Creative writing the full package...")
    pkg = creative(brief)

    show(brief, pkg)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out = PACKAGES_DIR / f"package_{stamp}.json"
    out.write_text(json.dumps({"brief": brief, "package": pkg}, indent=2))
    print(f"\n--- Saved to packages/{out.name} ---")
    print("Run again for another concept. Happy with a few in a row? -> Phase 4 (real video).")


if __name__ == "__main__":
    main()
