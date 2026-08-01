"""Finds and downloads stock B-roll for a scene's search query.

Two things keep clips fresh and varied across reels:
  1. It gathers MANY candidates per query (Pexels + Pixabay), not just the top one.
  2. It skips clips already used in past reels (tracked by id) and picks randomly
     among the best remaining — so no two reels reuse the same footage until the
     pool is genuinely exhausted.

find_clip() returns (local_path, clip_id) — the id lets the caller record what
was used. Returns (None, None) if nothing was found.
"""
import random

import requests

from config import PEXELS_API_KEY, PIXABAY_API_KEY


def _download(url: str, out_path) -> str:
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(out_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 16):
                f.write(chunk)
    return str(out_path)


def _pexels_candidates(query: str) -> list[tuple[str, str]]:
    if not PEXELS_API_KEY:
        return []
    r = requests.get(
        "https://api.pexels.com/videos/search",
        headers={"Authorization": PEXELS_API_KEY},
        params={"query": query, "orientation": "portrait", "per_page": 15, "size": "medium"},
        timeout=30,
    )
    if not r.ok:
        return []
    out = []
    for video in r.json().get("videos", []):
        mp4s = [f for f in video.get("video_files", []) if f.get("file_type") == "video/mp4"]
        portrait = [f for f in mp4s if (f.get("height") or 0) > (f.get("width") or 0)]
        pool = portrait or mp4s
        pool = [f for f in pool if f.get("link")]
        if not pool:
            continue
        pool.sort(key=lambda f: abs((f.get("height") or 0) - 1920))
        best = next((f for f in pool if (f.get("height") or 0) >= 1000), pool[0])
        out.append((f"pex_{video['id']}", best["link"]))
    return out


def _pixabay_candidates(query: str) -> list[tuple[str, str]]:
    if not PIXABAY_API_KEY:
        return []
    r = requests.get(
        "https://pixabay.com/api/videos/",
        params={"key": PIXABAY_API_KEY, "q": query, "per_page": 15},
        timeout=30,
    )
    if not r.ok:
        return []
    out = []
    for hit in r.json().get("hits", []):
        videos = hit.get("videos", {})
        for size in ("large", "medium", "small"):
            v = videos.get(size)
            if v and v.get("url"):
                out.append((f"pix_{hit['id']}", v["url"]))
                break
    return out


def find_clip(query: str, out_path, used_ids: set | None = None) -> tuple[str | None, str | None]:
    """Best-effort FRESH clip for `query`. Skips used_ids; randomizes for variety."""
    used_ids = used_ids or set()
    candidates: list[tuple[str, str]] = []
    try:
        candidates += _pexels_candidates(query)
    except Exception as e:  # noqa: BLE001
        print(f"  [footage] pexels failed for {query!r}: {e}")
    try:
        candidates += _pixabay_candidates(query)
    except Exception as e:  # noqa: BLE001
        print(f"  [footage] pixabay failed for {query!r}: {e}")
    if not candidates:
        return None, None

    # prefer clips we haven't used before; fall back to all if the pool is dry
    fresh = [c for c in candidates if c[0] not in used_ids]
    pool = fresh or candidates
    # pick randomly among the most-relevant handful -> variety without losing fit
    choice = random.choice(pool[:6])
    try:
        _download(choice[1], out_path)
        return str(out_path), choice[0]
    except Exception as e:  # noqa: BLE001
        print(f"  [footage] download failed for {query!r}: {e}")
        return None, None
