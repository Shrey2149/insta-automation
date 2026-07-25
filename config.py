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
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")

LESSONS_PATH = PROJECT_DIR / "lessons.md"  # the system's accumulated wisdom

# Voice — ElevenLabs first (best quality), Edge-TTS as automatic fallback.
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")
ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "")  # from your "My Voices"
ELEVENLABS_MODEL = os.getenv("ELEVENLABS_MODEL", "eleven_multilingual_v2")

# Edge-TTS fallback voice (free, unlimited, no key). Indian-English narrator.
# Alternatives: en-IN-NeerjaNeural (female), en-US-GuyNeural, en-GB-RyanNeural.
VOICE = os.getenv("VOICE", "en-IN-PrabhatNeural")
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY", "")


def require(name: str) -> str:
    """Fetch a key and stop with a clear message if it's missing."""
    value = os.getenv(name, "")
    if not value:
        raise SystemExit(
            f"Missing {name} in .env — see SETUP.md for where to get it."
        )
    return value
