"""Phase 3: turn lessons + history into a full reel plan — as text, no video yet.

Run:  python make_package.py

Two steps, mirroring the real architecture:
  1. STRATEGIST — reads lessons.md + recent performance, decides the next reel's
     concept and the ONE thing to experiment with (one-variable discipline).
  2. CREATIVE   — expands that brief into a complete package: voiceover script,
     on-screen hook, stock-footage search queries, caption, hashtags.

Saves the package to packages/ as JSON and prints it for you to judge.
"""
import argparse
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
overnight stay and solve a themed mystery. The video style is atmospheric stock
B-ROLL + voiceover + on-screen captions (no one talks to camera — it must work
as stock footage + narration).
"""

# The full range of angles this account should cover — rotate across these so
# the content doesn't collapse onto one theme (e.g. only birthdays).
CONTENT_PILLARS = """\
1.  Bachelor / bachelorette parties
2.  Corporate team outings & team-building
3.  Friends' weekend getaway / squad trip
4.  Couples' date night / anniversary
5.  Family gathering / reunion
6.  College & student groups, hostel squads
7.  Festival & seasonal specials (Halloween, Christmas, New Year, Diwali, long weekends)
8.  "Unique / unusual things to do in Delhi-NCR" (discovery angle)
9.  How the experience actually works / what a night looks like (educational)
10. For thriller, crime-show & detective fans (Sherlock/CID/Money-Heist vibe)
11. Birthday celebrations
12. Bored-of-the-usual (clubs, malls, cafes) contrast angle
13. First-time visitor FAQ / myth-busting
14. Behind-the-scenes: characters, clues, the mansion itself
"""

# The marketing-funnel intent of a reel. The user picks one in the Studio
# (or "auto" to let the strategist balance the funnel). Each stage changes WHO
# the reel is for and WHAT the CTA should do — not the topic, which still
# rotates across the pillars above.
FUNNEL_STAGES = {
    "awareness": {
        "label": "Awareness",
        "goal": "Reach cold strangers who have never heard of a murder-mystery "
                "staycation. Optimise for reach, shares and 'send this to a friend'.",
        "guidance": "Broad, relatable, curiosity- or trend-driven. Angles like "
                    "'did you know', 'unusual things to do in Delhi-NCR', 'POV', "
                    "or a stop-doing-the-same-thing contrast. Plant the idea and "
                    "spark 'wait, this actually exists?'. Do NOT hard-sell booking.",
        "cta": "a light share/tag/follow CTA (e.g. 'tag someone who'd love this', "
               "'follow for more') — NOT a booking push.",
    },
    "interest": {
        "label": "Interest",
        "goal": "Speak to people who now know it exists and are curious. Optimise "
                "for watch time, saves and comments.",
        "guidance": "Show HOW it works and what a night actually looks like — the "
                    "characters, the clues, the mansion, behind-the-scenes, "
                    "first-timer FAQ. Educational, story-driven, immersive detail "
                    "that rewards watching to the end.",
        "cta": "a save/comment/follow CTA (e.g. 'save this for your next plan', "
               "'comment which character you'd be').",
    },
    "desire": {
        "label": "Desire",
        "goal": "Push warm, ready-to-book viewers over the line. Optimise for DMs, "
                "link clicks and bookings.",
        "guidance": "Emotional payoff and FOMO. Make them picture THEIR group "
                    "living it (birthday, bachelorette, corporate, anniversary). "
                    "Vivid sensory night, the thrill, social-proof / testimonial "
                    "energy, limited-slots urgency.",
        "cta": "a strong booking CTA (e.g. 'DM to reserve your night', "
               "'book now, slots go fast', 'link in bio').",
    },
}


def _funnel_block(reel_type: str) -> str:
    """The funnel-stage instructions injected into the strategist prompt."""
    if reel_type in FUNNEL_STAGES:
        s = FUNNEL_STAGES[reel_type]
        return (f"FUNNEL STAGE — this reel MUST be a **{s['label'].upper()}** reel.\n"
                f"  Goal: {s['goal']}\n"
                f"  How to make it: {s['guidance']}\n"
                f'  Set funnel_stage to "{reel_type}" and shape hook_style, angle and '
                f"the CTA to this stage. The CTA should be {s['cta']}")
    # auto — let the strategist balance the funnel across recent reels
    lines = ["FUNNEL STAGE — choose the stage yourself to keep the funnel balanced:"]
    for name, s in FUNNEL_STAGES.items():
        lines.append(f"  - {name}: {s['goal']}")
    lines.append("Look at the [stage] tags on the recent reels above and pick the "
                 "stage that is LEAST represented. Set funnel_stage to your choice "
                 "and shape the hook and CTA to it.")
    return "\n".join(lines)


# ---- Step 1: STRATEGIST ----------------------------------------------------

BRIEF_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "content_pillar": {"type": "STRING"},
        "funnel_stage": {"type": "STRING"},
        "topic": {"type": "STRING"},
        "occasion_anchor": {"type": "STRING"},
        "hook_style": {"type": "STRING"},
        "angle": {"type": "STRING"},
        "target_length_s": {"type": "INTEGER"},
        "experiment": {"type": "STRING"},
        "rationale": {"type": "STRING"},
    },
    "required": ["content_pillar", "funnel_stage", "topic", "occasion_anchor",
                 "hook_style", "angle", "target_length_s", "experiment", "rationale"],
}

BRIEF_PROMPT = """\
{business}

CONTENT PILLARS — the range of angles this account should cover:
{pillars}

RECENTLY MADE (last several reels, newest first — each tagged with its funnel
[stage]. Do NOT repeat these pillars, topics, or hooks):
{recent}

{funnel}

Here are the current LESSONS about HOW to execute well (hook style, length, CTA,
pacing). These are craft rules that apply to EVERY topic — they are NOT a reason
to keep making the same kind of reel:

{lessons}

Recent performance for context (best & worst by watch time):
{history}

Decide the concept for the NEXT reel. THREE firm rules:
1. MUST BE UNIQUE — the concept has to be genuinely different from EVERY reel
   listed above. That means a different content_pillar AND a different specific
   topic AND a different hook idea. Do NOT produce a re-worded variation, a
   different city/number swap, or the same setup with a new occasion. If it
   could be mistaken for one of the recent reels, pick something else.
2. VARIETY FIRST — deliberately rotate the subject so the feed covers the whole
   business, not one theme. If recent reels leaned on one pillar (e.g.
   birthdays), choose a clearly different pillar.
3. Apply the craft lessons to whatever pillar you pick (concrete lead, strong
   hook, shareable, no blacklisted "unthinkable staycation" phrasing), and match
   the FUNNEL STAGE above.

Then pick ONE thing to EXPERIMENT with (hook style, length, or CTA phrasing) so
we can learn cleanly.

Set content_pillar to the pillar name you chose and funnel_stage to the stage.
Keep target_length_s 18-30. Return the brief.
"""


def recent_topics(limit: int = 12) -> str:
    """The pillar/stage/topic/hook of the last several packages, so we don't repeat."""
    items = []
    for p in sorted(PACKAGES_DIR.glob("package_*.json"), reverse=True)[:limit]:
        try:
            d = json.loads(p.read_text())
        except Exception:
            continue
        b = d.get("brief", {})
        pkg = d.get("package", {})
        pillar = b.get("content_pillar") or b.get("occasion_anchor") or "?"
        stage = b.get("funnel_stage") or "?"
        hook = (pkg.get("hook_text") or "").replace("\n", " ")[:50]
        items.append(f"  - [{stage}] {pillar}: {b.get('topic', '')[:70]}"
                     + (f" | hook: {hook}" if hook else ""))
    return "\n".join(items) if items else "  (none yet — this is the first reel)"


def strategist(lessons: str, history: str, recent: str, reel_type: str = "auto") -> dict:
    brief = gemini.generate_json(
        BRIEF_PROMPT.format(business=BUSINESS, pillars=CONTENT_PILLARS,
                            recent=recent, funnel=_funnel_block(reel_type),
                            lessons=lessons, history=history),
        schema=BRIEF_SCHEMA,
        system="You are a creative strategist who deliberately varies topics to keep a feed fresh.",
        temperature=0.9,
    )
    # If the user forced a stage, honour it regardless of what the model wrote.
    if reel_type in FUNNEL_STAGES:
        brief["funnel_stage"] = reel_type
    return brief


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
{stage_note}
Produce the complete reel package.

Requirements:
- hook_text: bold on-screen text for the first ~1.5 seconds. Must grab a scroller
  instantly and reflect the occasion/angle. Short (max ~7 words).
- voiceover_script: natural, punchy narration for the whole reel, timed to about
  {length} seconds when spoken (roughly {words} words). Conversational, builds
  intrigue, ends with a clear share-oriented CTA. No stage directions, just the
  words to be spoken. WRITE IT FOR THE EAR / TEXT-TO-SPEECH: use only plain
  letters and simple punctuation (. , ? !). NO dashes (— or -), NO emojis, NO
  hashtags, NO symbols (&, %, ₹, /), NO ALL-CAPS words. Write numbers as words
  when small (e.g. "eight to twelve friends", not "8-12"). Spell things the way
  they should be spoken so a voice engine never mispronounces them.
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
    stage = FUNNEL_STAGES.get(brief.get("funnel_stage", ""))
    stage_note = (
        f"\nThis is a {stage['label'].upper()} reel: {stage['goal']} "
        f"The caption CTA MUST be {stage['cta']}\n" if stage else ""
    )
    return gemini.generate_json(
        PACKAGE_PROMPT.format(
            business=BUSINESS, brief=json.dumps(brief, indent=2),
            length=length, words=words, stage_note=stage_note,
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
    ap = argparse.ArgumentParser(description="Generate one reel concept package.")
    ap.add_argument("--type", dest="reel_type", default="auto",
                    choices=["auto", *FUNNEL_STAGES.keys()],
                    help="funnel stage for this reel (default: auto — balance the funnel)")
    args = ap.parse_args()

    if not LESSONS_PATH.exists():
        raise SystemExit("No lessons.md yet — run analyze.py first.")
    lessons = LESSONS_PATH.read_text()
    history = recent_history()
    recent = recent_topics()

    label = FUNNEL_STAGES[args.reel_type]["label"] if args.reel_type in FUNNEL_STAGES else "Auto (balance funnel)"
    print(f"Funnel stage requested: {label}")
    print("Step 1/2 — Strategist deciding the concept...")
    print("  recently covered:\n" + recent)
    brief = strategist(lessons, history, recent, args.reel_type)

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
