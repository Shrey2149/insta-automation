"""Turns the voiceover script into narration audio + word timings.

Primary: ElevenLabs (best quality) — uses the /with-timestamps endpoint so we
get exact per-character timing, from which we build word timings.
Fallback: Microsoft Edge-TTS (free, unlimited, no key) — used automatically if
ElevenLabs isn't configured or fails (bad key, quota, library-voice block).

Returns (mp3_path, words) where words = [(text, start_s, end_s), ...].
"""
import asyncio
import base64

import requests

from config import (ELEVENLABS_API_KEY, ELEVENLABS_MODEL, ELEVENLABS_VOICE_ID,
                    VOICE)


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
    if ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID:
        try:
            words = _elevenlabs(text, out_mp3)
            print("      voice engine: ElevenLabs")
            return out_mp3, words
        except Exception as e:
            print(f"      ElevenLabs failed ({e}); falling back to Edge-TTS")
    words = _edge(text, out_mp3)
    print("      voice engine: Edge-TTS")
    return out_mp3, words
