"""Finds and downloads stock B-roll for a scene's search query.

Tries Pexels (portrait video) first, then Pixabay. Returns a local file path,
or None if nothing was found (the assembler then uses a dark slate so the
pipeline never breaks).
"""
import requests

from config import PEXELS_API_KEY, PIXABAY_API_KEY


def _download(url: str, out_path) -> str:
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(out_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 16):
                f.write(chunk)
    return str(out_path)


def _pexels(query: str, out_path) -> str | None:
    if not PEXELS_API_KEY:
        return None
    r = requests.get(
        "https://api.pexels.com/videos/search",
        headers={"Authorization": PEXELS_API_KEY},
        params={"query": query, "orientation": "portrait", "per_page": 5, "size": "medium"},
        timeout=30,
    )
    if not r.ok:
        return None
    for video in r.json().get("videos", []):
        mp4s = [f for f in video.get("video_files", []) if f.get("file_type") == "video/mp4"]
        # prefer portrait files with height >= 1280
        portrait = [f for f in mp4s if (f.get("height") or 0) > (f.get("width") or 0)]
        pool = portrait or mp4s
        pool = [f for f in pool if f.get("link")]
        if not pool:
            continue
        # closest height to 1920 but at least 1000px tall
        pool.sort(key=lambda f: abs((f.get("height") or 0) - 1920))
        best = next((f for f in pool if (f.get("height") or 0) >= 1000), pool[0])
        return _download(best["link"], out_path)
    return None


def _pixabay(query: str, out_path) -> str | None:
    if not PIXABAY_API_KEY:
        return None
    r = requests.get(
        "https://pixabay.com/api/videos/",
        params={"key": PIXABAY_API_KEY, "q": query, "per_page": 5},
        timeout=30,
    )
    if not r.ok:
        return None
    for hit in r.json().get("hits", []):
        videos = hit.get("videos", {})
        for size in ("large", "medium", "small"):
            v = videos.get(size)
            if v and v.get("url"):
                return _download(v["url"], out_path)
    return None


def find_clip(query: str, out_path) -> str | None:
    """Best-effort clip for `query`. Pexels portrait -> Pixabay -> None."""
    try:
        path = _pexels(query, out_path)
        if path:
            return path
    except Exception as e:
        print(f"  [footage] pexels failed for {query!r}: {e}")
    try:
        path = _pixabay(query, out_path)
        if path:
            return path
    except Exception as e:
        print(f"  [footage] pixabay failed for {query!r}: {e}")
    return None
