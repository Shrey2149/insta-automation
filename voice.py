"""Turns the voiceover script into narration audio + word timings.

Primary: ElevenLabs (best quality) — uses the /with-timestamps endpoint so we
get exact per-character timing, from which we build word timings.
Fallback: Microsoft Edge-TTS (free, unlimited, no key) — used automatically if
ElevenLabs isn't configured or fails (bad key, quota, library-voice block).

Returns (mp3_path, words) where words = [(text, start_s, end_s), ...].
"""
import asyncio
import base64
import re
import subprocess

import requests

from config import (ELEVENLABS_API_KEY, ELEVENLABS_MODEL, ELEVENLABS_VOICE_ID,
                    SARVAM_API_KEY, SARVAM_LANG, SARVAM_MODEL, SARVAM_SPEAKER,
                    VOICE, VOICE_ENGINE)

# Characters that make TTS engines mispronounce or pause oddly.
_REPLACEMENTS = {
    "’": "'", "‘": "'", "“": '"', "”": '"',      # smart quotes -> straight
    "–": ", ", "—": ", ", "−": ", ",              # dashes -> a clean pause
    "&": " and ", "%": " percent", "₹": " rupees ",
    "…": ".", "•": " ",
}


def _sanitize_for_tts(text: str) -> str:
    """Clean a script so it is spoken correctly (no odd symbols/pronunciations)."""
    if not text:
        return text
    for a, b in _REPLACEMENTS.items():
        text = text.replace(a, b)
    text = re.sub(r"(?<=\w)-(?=\w)", " ", text)   # in-word hyphen -> space (14-hour)
    text = re.sub(r"#\w+", "", text)               # drop stray hashtags
    text = re.sub(r"\s{2,}", " ", text).strip()
    if text and text[-1] not in ".!?":
        text += "."
    return text


# ---------------------------------------------------------------- Sarvam (Indian)

def _audio_duration(path: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nk=1:nw=1", path],
        capture_output=True, text=True,
    )
    return float(out.stdout.strip() or 0)


def _sarvam(text: str, out_mp3: str) -> list[tuple[str, float, float]]:
    if not (SARVAM_API_KEY and SARVAM_SPEAKER):
        raise RuntimeError("Sarvam not configured (need key + speaker)")
    resp = requests.post(
        "https://api.sarvam.ai/text-to-speech",
        headers={"api-subscription-key": SARVAM_API_KEY, "Content-Type": "application/json"},
        json={
            "text": text, "target_language_code": SARVAM_LANG,
            "model": SARVAM_MODEL, "speaker": SARVAM_SPEAKER,
            "output_audio_codec": "mp3", "enable_preprocessing": True,
        },
        timeout=120,
    )
    if not resp.ok:
        raise RuntimeError(f"Sarvam {resp.status_code}: {resp.text[:160]}")
    audios = resp.json().get("audios") or []
    if not audios:
        raise RuntimeError("Sarvam returned no audio")
    with open(out_mp3, "wb") as f:
        f.write(base64.b64decode(audios[0]))
    # Sarvam gives no timestamps -> interpolate word timings across the duration
    return _distribute(text, 0.0, _audio_duration(out_mp3))


# ---------------------------------------------------------------- ElevenLabs

def _words_from_alignment(alignment: dict) -> list[tuple[str, float, float]]:
    chars = alignment.get("characters", [])
    starts = alignment.get("character_start_times_seconds", [])
    ends = alignment.get("character_end_times_seconds", [])
    words: list[tuple[str, float, float]] = []
    cur, cur_start, prev_end = "", None, 0.0
    for c, s, e in zip(chars, starts, ends):
        if c.isspace():
            if cur:
                words.append((cur, cur_start, prev_end))
                cur, cur_start = "", None
        else:
            if cur_start is None:
                cur_start = s
            cur += c
            prev_end = e
    if cur:
        words.append((cur, cur_start, prev_end))
    return words


def _elevenlabs(text: str, out_mp3: str) -> list[tuple[str, float, float]]:
    if not (ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID):
        raise RuntimeError("ElevenLabs not configured (need key + voice id)")
    url = (f"https://api.elevenlabs.io/v1/text-to-speech/"
           f"{ELEVENLABS_VOICE_ID}/with-timestamps")
    resp = requests.post(
        url,
        headers={"xi-api-key": ELEVENLABS_API_KEY, "Content-Type": "application/json"},
        json={"text": text, "model_id": ELEVENLABS_MODEL},
        timeout=120,
    )
    if not resp.ok:
        raise RuntimeError(f"ElevenLabs {resp.status_code}: {resp.text[:160]}")
    data = resp.json()
    with open(out_mp3, "wb") as f:
        f.write(base64.b64decode(data["audio_base64"]))
    alignment = data.get("alignment") or data.get("normalized_alignment") or {}
    return _words_from_alignment(alignment)


# ---------------------------------------------------------------- Edge-TTS

def _distribute(text: str, start: float, dur: float) -> list[tuple[str, float, float]]:
    tokens = text.split()
    if not tokens:
        return []
    weights = [len(t) + 1 for t in tokens]
    total = sum(weights)
    out, t = [], start
    for tok, w in zip(tokens, weights):
        span = dur * (w / total)
        out.append((tok, t, t + span))
        t += span
    return out


async def _edge_async(text: str, out_mp3: str) -> list[tuple[str, float, float]]:
    import edge_tts
    comm = edge_tts.Communicate(text, VOICE)
    sentences: list[tuple[str, float, float]] = []
    with open(out_mp3, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] in ("SentenceBoundary", "WordBoundary"):
                sentences.append((chunk["text"], chunk["offset"] / 1e7, chunk["duration"] / 1e7))
    words: list[tuple[str, float, float]] = []
    for sent_text, start, dur in sentences:
        words.extend(_distribute(sent_text, start, dur))
    return words


def _edge(text: str, out_mp3: str) -> list[tuple[str, float, float]]:
    return asyncio.run(_edge_async(text, out_mp3))


# ---------------------------------------------------------------- public API

def synthesize(text: str, out_mp3: str) -> tuple[str, list[tuple[str, float, float]]]:
    """Narrate `text` using the selected engine, with Edge-TTS as a safety net."""
    text = _sanitize_for_tts(text)   # clean symbols so pronunciation is correct
    try:
        if VOICE_ENGINE == "sarvam" and SARVAM_API_KEY:
            words = _sarvam(text, out_mp3)
            print(f"      voice engine: Sarvam ({SARVAM_SPEAKER}, {SARVAM_LANG})")
            return out_mp3, words
        if VOICE_ENGINE == "elevenlabs" and ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID:
            words = _elevenlabs(text, out_mp3)
            print("      voice engine: ElevenLabs")
            return out_mp3, words
    except Exception as e:  # noqa: BLE001
        print(f"      {VOICE_ENGINE} failed ({e}); falling back to Edge-TTS")
    words = _edge(text, out_mp3)
    print("      voice engine: Edge-TTS")
    return out_mp3, words
