"""The brain's phone line — a small client for Google's Gemini API.

Plain REST (no extra SDK) so you can see exactly what goes out and comes back.
Every "thinking" job in the system (analyze, strategize, write scripts, QC)
calls generate() or generate_json() here.
"""
import json
import random
import time

import requests

from config import GEMINI_API_KEY, GEMINI_MODEL

BASE = "https://generativelanguage.googleapis.com/v1beta/models"
MAX_ATTEMPTS = 6  # rides out ~60s of 503 overload (2,4,8,16,30s + jitter)


def _backoff(attempt: int) -> float:
    return min(2 ** (attempt + 1), 30) + random.uniform(0, 1)


def _call(body: dict, model: str) -> str:
    """POST to Gemini with patient retries on overload/network blips."""
    url = f"{BASE}/{model}:generateContent"
    for attempt in range(MAX_ATTEMPTS):
        last = attempt == MAX_ATTEMPTS - 1
        try:
            resp = requests.post(url, params={"key": GEMINI_API_KEY}, json=body, timeout=120)
        except requests.RequestException as e:  # transient network error
            if last:
                raise RuntimeError(f"Gemini unreachable after {MAX_ATTEMPTS} tries: {e}")
            wait = _backoff(attempt)
            print(f"[gemini] network error ({e}); retrying in {wait:.0f}s...")
            time.sleep(wait)
            continue
        if resp.status_code == 429 or resp.status_code >= 500:  # rate limit / overload
            if last:
                raise RuntimeError(
                    f"Gemini overloaded ({resp.status_code}) — it kept failing after "
                    f"{MAX_ATTEMPTS} tries. This is on Google's side; try again in a minute."
                )
            wait = _backoff(attempt)
            print(f"[gemini] {resp.status_code} (rate/overload), retrying in {wait:.0f}s...")
            time.sleep(wait)
            continue
        if not resp.ok:
            raise RuntimeError(f"Gemini error {resp.status_code}: {resp.text[:400]}")

        data = resp.json()
        candidates = data.get("candidates", [])
        if not candidates:
            raise RuntimeError(f"Gemini returned no answer (safety block?): {data}")
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts).strip()
        if not text:
            reason = candidates[0].get("finishReason", "unknown")
            raise RuntimeError(f"Gemini returned empty text (finishReason={reason})")
        return text

    raise RuntimeError("Gemini kept failing after retries")


def generate(prompt: str, system: str | None = None,
             temperature: float = 0.7, model: str | None = None) -> str:
    """Free-text reply."""
    body: dict = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature},
    }
    if system:
        body["system_instruction"] = {"parts": [{"text": system}]}
    return _call(body, model or GEMINI_MODEL)


def generate_json(prompt: str, schema: dict, system: str | None = None,
                  temperature: float = 0.5, model: str | None = None) -> dict:
    """Guaranteed-parseable JSON reply, shaped to `schema` (Gemini schema subset).

    This is the bridge between the AI's creativity and code that needs exact
    fields — the reel-generator can then read package['scenes'][0]['search_query'].
    """
    body: dict = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "responseMimeType": "application/json",
            "responseSchema": schema,
        },
    }
    if system:
        body["system_instruction"] = {"parts": [{"text": system}]}
    text = _call(body, model or GEMINI_MODEL)
    return json.loads(text)
