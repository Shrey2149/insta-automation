"""Loads secrets from .env and defines shared paths.

Every other script imports from here, so keys live in exactly one place.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent
DATA_DIR = PROJECT_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

DB_PATH = DATA_DIR / "reels.db"  # legacy local SQLite (unused once Supabase is set)
TOKEN_PATH = DATA_DIR / "token.json"  # managed copy of the IG token (auto-renewed)

load_dotenv(PROJECT_DIR / ".env")

INSTAGRAM_APP_ID = os.getenv("INSTAGRAM_APP_ID", "")
INSTAGRAM_APP_SECRET = os.getenv("INSTAGRAM_APP_SECRET", "")
INSTAGRAM_ACCESS_TOKEN = os.getenv("INSTAGRAM_ACCESS_TOKEN", "")

# Cloud database (Supabase Postgres) — the connection string from SUPABASE.md
SUPABASE_DB_URL = os.getenv("SUPABASE_DB_URL", "")

# The brain — Gemini. Swap the model here (e.g. gemini-3.5-flash) anytime.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL") or "gemini-flash-latest"

LESSONS_PATH = PROJECT_DIR / "lessons.md"  # the system's accumulated wisdom

# --- Voice providers ---------------------------------------------------------
# Sarvam AI (best Indian voices — 39 speakers, Hinglish). Set SARVAM_API_KEY.
SARVAM_API_KEY = os.getenv("SARVAM_API_KEY", "")
SARVAM_SPEAKER = os.getenv("SARVAM_SPEAKER", "aditya")
SARVAM_LANG = os.getenv("SARVAM_LANG", "en-IN")      # en-IN (Hinglish-friendly) or hi-IN
SARVAM_MODEL = os.getenv("SARVAM_MODEL", "bulbul:v3")

# ElevenLabs (premium English narrators; library/Indian voices need a paid plan).
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")
ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "")
ELEVENLABS_MODEL = os.getenv("ELEVENLABS_MODEL", "eleven_multilingual_v2")

# Edge-TTS (free, unlimited, no key) — the always-available fallback.
VOICE = os.getenv("VOICE") or "en-IN-NeerjaExpressiveNeural"

# Which engine narrates: sarvam | elevenlabs | edge. Auto-picks the best set up.
VOICE_ENGINE = os.getenv("VOICE_ENGINE") or (
    "sarvam" if SARVAM_API_KEY else ("elevenlabs" if ELEVENLABS_VOICE_ID else "edge"))
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY", "")
# Freesound (free keyword sound-effects API). Optional — no key, no SFX, the
# reel just builds silent-of-effects as before. Get one at freesound.org/apiv2.
FREESOUND_API_KEY = os.getenv("FREESOUND_API_KEY", "")


def require(name: str) -> str:
    """Fetch a key and stop with a clear message if it's missing."""
    value = os.getenv(name, "")
    if not value:
        raise SystemExit(
            f"Missing {name} in .env — see SETUP.md for where to get it."
        )
    return value
