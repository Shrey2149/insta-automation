"""Learn from the most recently posted reel: grade it, find its drawbacks,
and fold the lessons back in so the next reel improves those areas.

Run:  python improve.py

This closes the loop: it pulls the latest reel's performance from Supabase,
compares it to the account's benchmarks, recovers the creative recipe that
produced it (by matching the caption to a generated package), then asks the AI
to critique it and rewrite lessons.md — which the Strategist reads next time.
"""
import difflib
import json

import db
import gemini
from config import LESSONS_PATH, PROJECT_DIR

PACKAGES_DIR = PROJECT_DIR / "packages"


def benchmarks(rows: list[dict]) -> dict:
    def avg(key, scale=1.0):
        vals = [(r.get(key) or 0) for r in rows]
        return (sum(vals) / len(vals) / scale) if vals else 0
    watches = sorted(((r.get("avg_watch_time_ms") or 0) / 1000) for r in rows)
    return {
        "n": len(rows),
        "avg_watch_s": round(avg("avg_watch_time_ms", 1000), 1),
        "best_watch_s": round(watches[-1], 1) if watches else 0,
        "median_watch_s": round(watches[len(watches) // 2], 1) if watches else 0,
        "avg_reach": round(avg("reach")),
        "avg_saves": round(avg("saved"), 1),
        "avg_shares": round(avg("shares"), 1),
    }


def match_package(caption: str) -> dict | None:
    """Recover the recipe that made this reel by matching its caption."""
    cap = (caption or "").lower().strip()
    if not cap:
        return None
    best, best_ratio = None, 0.0
    for p in sorted(PACKAGES_DIR.glob("package_*.json")):
        try:
            d = json.loads(p.read_text())
        except Exception:
            continue
        pkg_cap = (d.get("package", {}).get("caption", "") or "").lower().strip()
        ratio = difflib.SequenceMatcher(None, cap[:200], pkg_cap[:200]).ratio()
        if ratio > best_ratio:
            best, best_ratio = d, ratio
    return best if best_ratio > 0.45 else None


CRITIQUE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "report_card": {"type": "STRING"},
        "drawbacks": {"type": "ARRAY", "items": {"type": "STRING"}},
        "improvements_for_next_reel": {"type": "ARRAY", "items": {"type": "STRING"}},
        "updated_lessons_md": {"type": "STRING"},
    },
    "required": ["report_card", "drawbacks", "improvements_for_next_reel", "updated_lessons_md"],
}

PROMPT = """\
You are the analytics brain of a self-improving Instagram reel machine for
@mysterymansion.in (a real-life murder-mystery staycation business in Delhi-NCR).

A new reel was just posted. Judge it honestly against the account's own history,
find its DRAWBACKS, and update the lessons so the NEXT reel improves those areas.

THE NEW REEL
Caption: {caption}
Posted:  {posted}
Metrics: avg watch {watch}s | views {views} | reach {reach} | saves {saves} | shares {shares} | comments {comments}

THE RECIPE THAT MADE IT (recovered from the generator; may be null if unmatched)
{recipe}

ACCOUNT BENCHMARKS (what "good" looks like here)
{bench}

CURRENT LESSONS (rewrite these — keep what still holds, revise what this reel teaches)
{lessons}

IMPORTANT CALIBRATION:
- If reach/views are very low, this reel is still fresh; treat its numbers as
  PRELIMINARY and say so — don't over-correct on one thin data point.
- Be specific and evidence-based. Tie every drawback to a number or a concrete
  creative choice (hook, length, topic, voice, pacing, CTA).

Return:
- report_card: 2-3 sentences — how this reel did vs benchmarks, plainly.
- drawbacks: the specific weak spots of THIS reel (each tied to evidence).
- improvements_for_next_reel: concrete, actionable changes the generator should
  make next time to fix those drawbacks (these steer the next concept).
- updated_lessons_md: the FULL rewritten lessons.md (markdown), folding in what
  this reel taught, with confidence levels and sample sizes.
"""


def main() -> None:
    conn = db.connect()
    rows = db.latest_snapshots(conn)
    conn.close()
    if not rows:
        raise SystemExit("No reels in the database — run collect_metrics.py first.")

    latest = max(rows, key=lambda r: r.get("posted_at") or "")
    bench = benchmarks(rows)
    recipe = match_package(latest.get("caption", ""))
    recipe_txt = "null (couldn't match this reel to a generated package)"
    if recipe:
        b = recipe.get("brief", {})
        recipe_txt = json.dumps({
            "topic": b.get("topic"), "hook_style": b.get("hook_style"),
            "occasion_anchor": b.get("occasion_anchor"),
            "experiment": b.get("experiment"),
            "hook_text": recipe.get("package", {}).get("hook_text"),
        }, indent=2)

    lessons = LESSONS_PATH.read_text() if LESSONS_PATH.exists() else "(none yet)"
    watch = round((latest.get("avg_watch_time_ms") or 0) / 1000, 1)

    print(f"Analyzing the latest reel (posted {latest.get('posted_at')})...")
    print(f"  watch {watch}s | views {latest.get('views')} | reach {latest.get('reach')} "
          f"| saves {latest.get('saved')} | shares {latest.get('shares')}\n")

    result = gemini.generate_json(
        PROMPT.format(
            caption=(latest.get("caption") or "(none)")[:400],
            posted=latest.get("posted_at"), watch=watch,
            views=latest.get("views"), reach=latest.get("reach"),
            saves=latest.get("saved"), shares=latest.get("shares"),
            comments=latest.get("comments"),
            recipe=recipe_txt, bench=json.dumps(bench, indent=2), lessons=lessons,
        ),
        schema=CRITIQUE_SCHEMA,
        system="You are a precise, honest social-media analyst. Evidence over platitudes.",
        temperature=0.4,
    )

    print("=" * 68)
    print("REPORT CARD\n")
    print(" ", result["report_card"].replace("\n", "\n  "))
    print("\nDRAWBACKS")
    for d in result["drawbacks"]:
        print("  •", d)
    print("\nWHAT THE NEXT REEL WILL FIX")
    for i in result["improvements_for_next_reel"]:
        print("  →", i)
    print("=" * 68)

    LESSONS_PATH.write_text(result["updated_lessons_md"].rstrip() + "\n")
    print(f"\nLessons updated -> {LESSONS_PATH.name}. The next concept will act on this.")


if __name__ == "__main__":
    main()
