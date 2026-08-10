"""Local web control panel for the reel machine.

Run:  ./venv/bin/python app.py   then open  http://localhost:5001

It's a thin wrapper: the browser triggers the SAME scripts you run by hand
(collect_metrics.py, analyze.py, make_package.py, make_video.py). Long jobs run
in background threads and stream their logs to the page.
"""
import json
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

import db
import instagram
from config import LESSONS_PATH, PROJECT_DIR

app = Flask(__name__, static_folder="static", static_url_path="/static")
PY = sys.executable
PACKAGES_DIR = PROJECT_DIR / "packages"
OUTPUT_DIR = PROJECT_DIR / "output"
ENV_PATH = PROJECT_DIR / ".env"

SAMPLES_DIR = PROJECT_DIR / "data" / "samples"
SAMPLES_DIR.mkdir(parents=True, exist_ok=True)

jobs: dict[str, dict] = {}
_account_cache: dict = {"data": None, "at": 0}


# ---------------------------------------------------------------- job runner

def _run_job(job_id: str, cmd: list[str], on_done=None) -> None:
    job = jobs[job_id]
    job["status"] = "running"
    try:
        proc = subprocess.Popen(
            [PY, "-u", *cmd], cwd=PROJECT_DIR,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
        )
        for line in proc.stdout:
            job["log"].append(line.rstrip())
            job["log"] = job["log"][-400:]
        proc.wait()
        job["status"] = "done" if proc.returncode == 0 else "error"
        if on_done and proc.returncode == 0:
            job["result"] = on_done()
    except Exception as e:  # noqa: BLE001
        job["log"].append(f"[error] {e}")
        job["status"] = "error"


def start_job(cmd: list[str], on_done=None) -> str:
    jid = uuid.uuid4().hex[:8]
    jobs[jid] = {"status": "queued", "log": [], "result": None}
    threading.Thread(target=_run_job, args=(jid, cmd, on_done), daemon=True).start()
    return jid


def newest(glob_pat: str):
    files = sorted((PROJECT_DIR).glob(glob_pat))
    return files[-1] if files else None


# ---------------------------------------------------------------- pages

@app.route("/")
def index():
    return send_from_directory("static", "index.html")


# ---------------------------------------------------------------- account + reels

@app.route("/api/account")
def api_account():
    if _account_cache["data"] and time.time() - _account_cache["at"] < 300:
        return jsonify(_account_cache["data"])
    try:
        prof = instagram.get_profile()
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": str(e)}), 502
    _account_cache.update(data=prof, at=time.time())
    return jsonify(prof)


@app.route("/api/reels")
def api_reels():
    conn = db.connect()
    rows = db.latest_snapshots(conn)
    conn.close()
    out = []
    for r in rows:
        d = dict(r)
        d.pop("id", None)  # drop the ambiguous joined id
        out.append(d)
    out.sort(key=lambda r: r.get("avg_watch_time_ms") or 0, reverse=True)
    return jsonify(out)


@app.route("/api/collect", methods=["POST"])
def api_collect():
    return jsonify({"job": start_job(["collect_metrics.py"])})


# ---------------------------------------------------------------- lessons

@app.route("/api/lessons", methods=["GET", "POST"])
def api_lessons():
    if request.method == "POST":
        LESSONS_PATH.write_text(request.json.get("content", ""))
        return jsonify({"ok": True})
    text = LESSONS_PATH.read_text() if LESSONS_PATH.exists() else ""
    return jsonify({"content": text})


@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    return jsonify({"job": start_job(
        ["analyze.py"],
        on_done=lambda: {"lessons": LESSONS_PATH.read_text()},
    )})


# ---------------------------------------------------------------- studio

@app.route("/api/packages")
def api_packages():
    out = []
    for p in sorted(PACKAGES_DIR.glob("package_*.json"), reverse=True):
        try:
            d = json.loads(p.read_text())
            out.append({
                "file": p.name,
                "topic": d.get("brief", {}).get("topic", ""),
                "funnel_stage": d.get("brief", {}).get("funnel_stage", ""),
                "hook": d.get("package", {}).get("hook_text", ""),
            })
        except Exception:  # noqa: BLE001
            continue
    return jsonify(out)


@app.route("/api/package/<name>")
def api_package(name):
    p = PACKAGES_DIR / Path(name).name
    if not p.exists():
        return jsonify({"error": "not found"}), 404
    return jsonify(json.loads(p.read_text()))


GENERATE_TYPES = {"auto", "awareness", "interest", "desire"}


@app.route("/api/generate", methods=["POST"])
def api_generate():
    body = request.get_json(silent=True) or {}
    reel_type = body.get("reel_type", "auto")
    if reel_type not in GENERATE_TYPES:
        reel_type = "auto"
    def done():
        p = newest("packages/package_*.json")
        return {"file": p.name, "package": json.loads(p.read_text())} if p else {}
    return jsonify({"job": start_job(["make_package.py", "--type", reel_type], on_done=done)})


@app.route("/api/produce", methods=["POST"])
def api_produce():
    name = Path(request.json["file"]).name
    def done():
        v = newest("output/reel_*.mp4")
        return {"video": v.name} if v else {}
    return jsonify({"job": start_job(["make_video.py", f"packages/{name}"], on_done=done)})


# ---------------------------------------------------------------- library

@app.route("/api/videos")
def api_videos():
    OUTPUT_DIR.mkdir(exist_ok=True)
    vids = sorted(OUTPUT_DIR.glob("reel_*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    return jsonify([
        {"name": v.name, "size_mb": round(v.stat().st_size / 1e6, 1),
         "mtime": int(v.stat().st_mtime)}
        for v in vids
    ])


@app.route("/media/<name>")
def media(name):
    return send_from_directory(OUTPUT_DIR, Path(name).name, conditional=True)


# ---------------------------------------------------------------- settings

SETTINGS_KEYS = ["VOICE", "ELEVENLABS_VOICE_ID", "GEMINI_MODEL",
                 "VOICE_ENGINE", "SARVAM_SPEAKER", "SARVAM_LANG"]

# Sarvam AI — premium Indian voices (39 total; a curated set with a M/F mix).
SARVAM_VOICES = [
    {"engine": "sarvam", "voice": "aditya", "name": "Aditya — male"},
    {"engine": "sarvam", "voice": "rahul", "name": "Rahul — male"},
    {"engine": "sarvam", "voice": "kabir", "name": "Kabir — male"},
    {"engine": "sarvam", "voice": "vijay", "name": "Vijay — male"},
    {"engine": "sarvam", "voice": "dev", "name": "Dev — male"},
    {"engine": "sarvam", "voice": "priya", "name": "Priya — female"},
    {"engine": "sarvam", "voice": "neha", "name": "Neha — female"},
    {"engine": "sarvam", "voice": "kavya", "name": "Kavya — female"},
    {"engine": "sarvam", "voice": "shreya", "name": "Shreya — female"},
    {"engine": "sarvam", "voice": "ishita", "name": "Ishita — female"},
]

# Free Indian voices (Edge-TTS) — no cost, no key.
INDIAN_VOICES = [
    {"engine": "edge", "voice": "en-IN-NeerjaExpressiveNeural", "name": "Neerja — Indian English, expressive (F)"},
    {"engine": "edge", "voice": "en-IN-PrabhatNeural", "name": "Prabhat — Indian English (M)"},
    {"engine": "edge", "voice": "en-IN-NeerjaNeural", "name": "Neerja — Indian English (F)"},
    {"engine": "edge", "voice": "hi-IN-MadhurNeural", "name": "Madhur — Hindi (M)"},
    {"engine": "edge", "voice": "hi-IN-SwaraNeural", "name": "Swara — Hindi (F)"},
]
# ElevenLabs narrator voices that work on the free tier (English, premium quality).
ELEVEN_VOICES = [
    {"engine": "elevenlabs", "voice": "pqHfZKP75CvOlQylNhV4", "name": "Bill — documentary narrator (EN)"},
    {"engine": "elevenlabs", "voice": "nPczCjzI2devNBz1zQrb", "name": "Brian — deep narrator (EN)"},
    {"engine": "elevenlabs", "voice": "N2lVS1w4EtoT3dr4eOWO", "name": "Callum — intense, suspenseful (EN)"},
    {"engine": "elevenlabs", "voice": "JBFqnCBsd6RMkjVDRZzb", "name": "George — warm, mature (EN)"},
]
SAMPLE_LINE = "From the shadows of the old mansion, a new mystery begins tonight."


@app.route("/api/voice_preview")
def voice_preview():
    engine = request.args.get("engine", "edge")
    voice = request.args.get("voice", "")
    key = f"{engine}__{voice}".replace("/", "_")
    path = SAMPLES_DIR / f"{key}.mp3"
    if not path.exists():
        try:
            if engine == "sarvam":
                import base64
                from config import (SARVAM_API_KEY, SARVAM_LANG, SARVAM_MODEL)
                r = __import__("requests").post(
                    "https://api.sarvam.ai/text-to-speech",
                    headers={"api-subscription-key": SARVAM_API_KEY, "Content-Type": "application/json"},
                    json={"text": SAMPLE_LINE, "target_language_code": SARVAM_LANG,
                          "model": SARVAM_MODEL, "speaker": voice, "output_audio_codec": "mp3"},
                    timeout=90)
                if not r.ok:
                    return jsonify({"error": r.text[:160]}), 502
                path.write_bytes(base64.b64decode(r.json()["audios"][0]))
            elif engine == "elevenlabs":
                from config import ELEVENLABS_API_KEY, ELEVENLABS_MODEL
                r = __import__("requests").post(
                    f"https://api.elevenlabs.io/v1/text-to-speech/{voice}",
                    headers={"xi-api-key": ELEVENLABS_API_KEY, "Content-Type": "application/json"},
                    json={"text": SAMPLE_LINE, "model_id": ELEVENLABS_MODEL}, timeout=90)
                if not r.ok:
                    return jsonify({"error": r.text[:160]}), 502
                path.write_bytes(r.content)
            else:
                # run edge-tts in a clean subprocess — its async client hangs
                # inside a Flask request thread
                code = ("import asyncio,edge_tts;"
                        f"asyncio.run(edge_tts.Communicate({SAMPLE_LINE!r},{voice!r})"
                        f".save({str(path)!r}))")
                subprocess.run([PY, "-c", code], timeout=40, check=True)
        except Exception as e:  # noqa: BLE001
            return jsonify({"error": str(e)}), 502
    return send_from_directory(SAMPLES_DIR, path.name, conditional=True)


@app.route("/api/settings", methods=["GET", "POST"])
def api_settings():
    env = {}
    if ENV_PATH.exists():
        for ln in ENV_PATH.read_text().splitlines():
            if "=" in ln and not ln.strip().startswith("#"):
                k, _, v = ln.partition("=")
                env[k.strip()] = v.strip().strip('"')

    if request.method == "POST":
        updates = {k: request.json[k] for k in SETTINGS_KEYS if k in request.json}
        env.update(updates)
        lines = ENV_PATH.read_text().splitlines() if ENV_PATH.exists() else []
        seen = set()
        out = []
        for ln in lines:
            k = ln.split("=", 1)[0].strip() if "=" in ln else None
            if k in updates:
                out.append(f"{k}={updates[k]}")
                seen.add(k)
            else:
                out.append(ln)
        for k, v in updates.items():
            if k not in seen:
                out.append(f"{k}={v}")
        ENV_PATH.write_text("\n".join(out) + "\n")
        return jsonify({"ok": True})

    # GET — expose only the safe (non-secret) settings, with effective defaults
    from config import GEMINI_MODEL as GM, VOICE as VC, VOICE_ENGINE as VE
    has_eleven = bool(env.get("ELEVENLABS_API_KEY"))
    has_sarvam = bool(env.get("SARVAM_API_KEY"))
    vals = {k: env.get(k, "") for k in SETTINGS_KEYS}
    vals["GEMINI_MODEL"] = vals["GEMINI_MODEL"] or GM
    vals["VOICE"] = vals["VOICE"] or VC
    engine = vals["VOICE_ENGINE"] or VE
    if engine == "sarvam":
        current = {"engine": "sarvam", "voice": vals["SARVAM_SPEAKER"] or "aditya"}
    elif engine == "elevenlabs":
        current = {"engine": "elevenlabs", "voice": vals["ELEVENLABS_VOICE_ID"]}
    else:
        current = {"engine": "edge", "voice": vals["VOICE"]}
    return jsonify(vals | {
        "has_elevenlabs": has_eleven, "has_sarvam": has_sarvam,
        "sarvam_voices": SARVAM_VOICES if has_sarvam else [],
        "indian_voices": INDIAN_VOICES,
        "eleven_voices": ELEVEN_VOICES if has_eleven else [],
        "current": current,
    })


# ---------------------------------------------------------------- jobs

@app.route("/api/job/<jid>")
def api_job(jid):
    job = jobs.get(jid)
    if not job:
        return jsonify({"error": "no such job"}), 404
    return jsonify(job)


if __name__ == "__main__":
    print("Reel Machine control panel -> http://localhost:5001")
    app.run(port=5001, debug=False, threaded=True)
