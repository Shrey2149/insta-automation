"""Instagram Graph API client.

Three jobs:
  1. Hold the access token and RENEW it automatically (tokens die at 60 days;
     we refresh whenever ours is older than 7 days, so it can never expire).
  2. Read: profile, media list, per-reel insights.
  3. (Phase 5 will add: publish.)

The token lives in data/token.json once seeded from .env — after the first
run you never touch tokens again.
"""
import json
import time
from datetime import datetime, timezone

import requests

from config import INSTAGRAM_ACCESS_TOKEN, TOKEN_PATH

API = "https://graph.instagram.com/v23.0"
REFRESH_URL = "https://graph.instagram.com/refresh_access_token"

# Metrics available for reels. Instagram occasionally renames these between
# API versions, so we request them one-by-one and skip any it rejects.
REEL_METRICS = [
    "views",
    "reach",
    "likes",
    "comments",
    "shares",
    "saved",
    "total_interactions",
    "ig_reels_avg_watch_time",
    "ig_reels_video_view_total_time",
]


# ---------------------------------------------------------------- token care

def _load_token_state() -> dict:
    if TOKEN_PATH.exists():
        return json.loads(TOKEN_PATH.read_text())
    if not INSTAGRAM_ACCESS_TOKEN:
        raise SystemExit(
            "No token found. Put INSTAGRAM_ACCESS_TOKEN in .env (SETUP.md Step B/C)."
        )
    state = {
        "access_token": INSTAGRAM_ACCESS_TOKEN,
        "refreshed_at": datetime.now(timezone.utc).isoformat(),
    }
    TOKEN_PATH.write_text(json.dumps(state, indent=2))
    return state


def _days_since(iso: str) -> float:
    then = datetime.fromisoformat(iso)
    return (datetime.now(timezone.utc) - then).total_seconds() / 86400


def get_token() -> str:
    """Return a valid token, refreshing it if it's more than 7 days old.

    Instagram's rule: a long-lived token can be refreshed any time after it is
    24h old, and refreshing resets its 60-day clock. Refreshing weekly means
    expiry is impossible as long as the scripts run at least once every 60 days.
    """
    state = _load_token_state()
    if _days_since(state["refreshed_at"]) > 7:
        resp = requests.get(
            REFRESH_URL,
            params={
                "grant_type": "ig_refresh_token",
                "access_token": state["access_token"],
            },
            timeout=30,
        )
        if resp.ok:
            state = {
                "access_token": resp.json()["access_token"],
                "refreshed_at": datetime.now(timezone.utc).isoformat(),
            }
            TOKEN_PATH.write_text(json.dumps(state, indent=2))
            print("[token] refreshed — good for another 60 days")
        else:
            # Token still works until its original expiry; warn, don't crash.
            print(f"[token] refresh failed ({resp.status_code}): {resp.text[:200]}")
    return state["access_token"]


# ---------------------------------------------------------------- API calls

def _get(path: str, **params) -> dict:
    """GET with the token attached, clear errors, and gentle rate-limit retry."""
    params["access_token"] = get_token()
    for attempt in range(3):
        resp = requests.get(f"{API}/{path}", params=params, timeout=30)
        if resp.status_code == 429 or resp.status_code >= 500:
            wait = 2 ** (attempt + 1)
            print(f"[api] {resp.status_code} on {path}, retrying in {wait}s...")
            time.sleep(wait)
            continue
        if not resp.ok:
            raise RuntimeError(f"Instagram API error on {path}: {resp.text}")
        return resp.json()
    raise RuntimeError(f"Instagram API kept failing on {path}")


def get_profile() -> dict:
    """Who am I? Used by check_setup.py to prove the token works."""
    return _get(
        "me",
        fields="user_id,username,account_type,followers_count,media_count",
    )


def get_all_media() -> list[dict]:
    """Every post on the account (paginated — Instagram returns ~25 at a time)."""
    media: list[dict] = []
    data = _get(
        "me/media",
        fields="id,caption,media_type,media_product_type,permalink,timestamp",
        limit=50,
    )
    while True:
        media.extend(data.get("data", []))
        next_url = data.get("paging", {}).get("next")
        if not next_url:
            break
        resp = requests.get(next_url, timeout=30)  # next_url already has the token
        resp.raise_for_status()
        data = resp.json()
    return media


def get_reel_insights(media_id: str) -> dict:
    """Fetch performance numbers for one reel.

    Requested metric-by-metric so one unsupported name (Meta renames things
    between API versions) doesn't sink the whole call.
    """
    results: dict = {}
    for metric in REEL_METRICS:
        try:
            data = _get(f"{media_id}/insights", metric=metric)
            for item in data.get("data", []):
                values = item.get("values") or [{}]
                results[item["name"]] = values[0].get("value")
        except RuntimeError as e:
            if "does not support" in str(e) or "invalid" in str(e).lower():
                continue  # metric not available for this media — fine
            raise
    return results
