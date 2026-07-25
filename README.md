# insta-automation — the Zero-Rupee Reel Machine

A personal system that decides, creates, posts, measures, and learns —
reels on autopilot, using only free tools.

Blueprint & full explanation: see the project guide artifact
("The Zero-Rupee Reel Machine").

## Status

- [x] **Phase 1 — Plug into Instagram**: token auto-renewal, metrics
      collector, Supabase cloud database
- [x] **Phase 2 — First lessons**: `analyze.py` — Gemini reads your reels
      from Supabase and writes `lessons.md`
- [x] **Phase 3 — Paper reels**: `make_package.py` — Strategist + Creative
      produce a full reel plan (script, footage queries, caption) as JSON
- [x] **Phase 4 — Real video, local only**: `make_video.py` — footage
      (Pexels/Pixabay) + voice (Edge-TTS) + karaoke captions (Pillow overlays)
      + ffmpeg -> a 1080x1920 MP4 in output/
- [ ] Phase 5 — Publish with approval tap
- [ ] Phase 6 — Hands off (scheduler on)

## Quick start

Do SETUP.md steps A–C first (manual, ~1 evening), then:

```
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python check_setup.py       # proves the token works
python collect_metrics.py   # pulls your reels' stats into data/reels.db
```

## Files

| File | Job |
|---|---|
| `SETUP.md` | Step-by-step manual setup (Meta app, keys) |
| `config.py` | Loads keys from `.env`, shared paths |
| `db.py` | The memory — SQLite schema + helpers |
| `instagram.py` | Graph API client + automatic token renewal |
| `check_setup.py` | Verifies keys + token |
| `collect_metrics.py` | Pulls reels + insights, prints leaderboard |
