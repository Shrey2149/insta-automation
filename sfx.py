"""Finds a scene-relevant sound effect from Freesound (keyword search).

Mirrors footage.py: best-effort, graceful. find_sfx() returns a local mp3 path
matching the query's mood, or None if there's no key / no match / download fails
— in which case the reel just builds without that effect.

We download Freesound's *preview* mp3 (public URL, no OAuth needed); only the
original-quality file needs OAuth2, which we don't use.
"""
import requests

from config import FREESOUND_API_KEY

_SEARCH = "https://freesound.org/apiv2/search/text/"


def find_sfx(query: str, out_path) -> str | None:
    """A short SFX clip matching `query`, or None. Prefers 1-15s ambient sounds."""
    if not (FREESOUND_API_KEY and query):
        return None
    try:
        r = requests.get(
            _SEARCH,
            params={
                "query": query,
                "token": FREESOUND_API_KEY,
                "filter": "duration:[1 TO 15]",
                "fields": "previews",
                "page_size": 15,
                "sort": "score",
            },
            timeout=30,
        )
        if not r.ok:
            print(f"  [sfx] freesound {r.status_code} for {query!r}")
            return None
        results = r.json().get("results", [])
        url = next(
            (hit["previews"]["preview-hq-mp3"]
             for hit in results if hit.get("previews", {}).get("preview-hq-mp3")),
            None,
        )
        if not url:
            return None
        with requests.get(url, stream=True, timeout=60) as resp:
            resp.raise_for_status()
            with open(out_path, "wb") as f:
                for chunk in resp.iter_content(chunk_size=1 << 16):
                    f.write(chunk)
        return str(out_path)
    except Exception as e:  # noqa: BLE001
        print(f"  [sfx] failed for {query!r}: {e}")
        return None
