"""Phase 4: build a real MP4 from a package — footage + voice + captions.

Run:  python make_video.py                 (uses the newest package in packages/)
      python make_video.py packages/x.json (a specific package)

Pipeline:
  1. voice   — script -> narration.mp3 + word timings (Edge-TTS)
  2. footage — each scene's query -> a stock clip (Pexels/Pixabay)
  3. video   — normalise each clip to 1080x1920, fit to the voice length, concat
  4. captions— word-timed karaoke subtitles + hook overlay (ASS)
  5. burn    — ffmpeg overlays audio + subtitles -> output/reel_<stamp>.mp4

Nothing is posted. You just watch the file.
"""
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import captions
import footage
import sfx
import voice
from config import PROJECT_DIR

PACKAGES_DIR = PROJECT_DIR / "packages"
OUTPUT_DIR = PROJECT_DIR / "output"
WORK_DIR = PROJECT_DIR / "data" / "work"
USED_CLIPS_PATH = PROJECT_DIR / "data" / "used_clips.json"
W, H, FPS = 1080, 1920, 30


def load_used() -> list[str]:
    if USED_CLIPS_PATH.exists():
        try:
            return json.loads(USED_CLIPS_PATH.read_text())
        except Exception:  # noqa: BLE001
            return []
    return []


def save_used(ids: list[str]) -> None:
    # keep only the most recent 300 so old clips eventually become reusable
    USED_CLIPS_PATH.write_text(json.dumps(ids[-300:]))


def run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed:\n{' '.join(cmd)}\n{proc.stderr[-800:]}")


def probe_duration(path: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nk=1:nw=1", path],
        capture_output=True, text=True,
    )
    return float(out.stdout.strip() or 0)


def latest_package() -> Path:
    pkgs = sorted(PACKAGES_DIR.glob("package_*.json"))
    if not pkgs:
        raise SystemExit("No packages yet — run make_package.py first.")
    return pkgs[-1]


def normalize_clip(src: str, dur: float, out: str) -> None:
    """Scale+crop to 1080x1920, loop if short, cut to `dur`, drop audio."""
    run([
        "ffmpeg", "-y", "-stream_loop", "-1", "-i", src, "-t", f"{dur:.3f}",
        "-an", "-vf",
        f"scale={W}:{H}:force_original_aspect_ratio=increase,"
        f"crop={W}:{H},"
        # subtle unifying "mystery" grade so mixed stock clips feel like one reel
        f"eq=contrast=1.08:brightness=-0.03:saturation=1.06,"
        f"vignette=PI/5,fps={FPS},setsar=1",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "23",
        out,
    ])


def slate(dur: float, out: str) -> None:
    """Dark fallback clip when no footage is found for a query."""
    run([
        "ffmpeg", "-y", "-f", "lavfi", "-i",
        f"color=c=0x14100f:s={W}x{H}:d={dur:.3f}:r={FPS}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", out,
    ])


def _mix_filter(sfx_inputs: list[tuple[float, float, str]]) -> str:
    """ffmpeg filter_complex: narration (input 0) + each SFX ducked low, trimmed
    to its scene and delayed to the scene's start. Voice stays at full level."""
    parts, labels = [], []
    for k, (start, dur, _path) in enumerate(sfx_inputs, start=1):
        ms = int(start * 1000)
        parts.append(f"[{k}:a]atrim=0:{dur:.3f},adelay={ms}|{ms},volume=0.22[s{k}]")
        labels.append(f"[s{k}]")
    parts.append(f"[0:a]{''.join(labels)}amix=inputs={len(sfx_inputs) + 1}"
                 f":duration=first:normalize=0[a]")
    return ";".join(parts)


def build_audio_mix(voice_mp3: str, sfx_inputs: list[tuple[float, float, str]],
                    out_mp3: str) -> str:
    """Mix scene SFX under the narration. No SFX -> return the voice track as-is."""
    if not sfx_inputs:
        return voice_mp3
    cmd = ["ffmpeg", "-y", "-i", voice_mp3]
    for _s, _d, path in sfx_inputs:
        cmd += ["-i", path]
    cmd += ["-filter_complex", _mix_filter(sfx_inputs), "-map", "[a]",
            "-c:a", "libmp3lame", "-q:a", "2", out_mp3]
    run(cmd)
    return out_mp3


def main() -> None:
    pkg_path = Path(sys.argv[1]) if len(sys.argv) > 1 else latest_package()
    data = json.loads(pkg_path.read_text())
    pkg = data["package"]
    print(f"Building from {pkg_path.name}\n")

    OUTPUT_DIR.mkdir(exist_ok=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    for old in WORK_DIR.glob("*"):
        old.unlink()

    # 1. VOICE ---------------------------------------------------------------
    print("1/5 voice — narrating script...")
    voice_raw = str(WORK_DIR / "voice_raw.mp3")
    voice_mp3 = str(WORK_DIR / "voice.mp3")
    _, words = voice.synthesize(pkg["voiceover_script"], voice_raw)
    # loudness-normalise so the narration is clearly audible on any player
    run(["ffmpeg", "-y", "-i", voice_raw, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
         "-c:a", "libmp3lame", "-q:a", "2", voice_mp3])
    total = probe_duration(voice_mp3)
    print(f"      narration: {total:.1f}s, {len(words)} words timed")

    # 2 + 3. FOOTAGE + NORMALISE --------------------------------------------
    scenes = pkg["scenes"]
    planned = sum(s.get("duration_s", 0) for s in scenes) or total
    used = load_used()                 # clips used by past reels (skip these)
    used_set = set(used)
    this_reel: list[str] = []          # clips picked within this reel (no dupes)
    segments = []
    scene_specs = []                   # (scene n, start_s, dur_s, sfx_query) for audio
    t_cursor = 0.0
    for s in scenes:
        n = s["scene_number"]
        share = s.get("duration_s", planned / len(scenes)) / planned
        dur = max(1.5, total * share)  # fit scenes to the actual narration length
        seg = str(WORK_DIR / f"seg_{n:02d}.mp4")
        query = s["search_query"]
        print(f"2/5 footage — scene {n}: {query!r}")
        raw, cid = footage.find_clip(
            query, str(WORK_DIR / f"raw_{n:02d}.mp4"), used_set | set(this_reel))
        if cid:
            this_reel.append(cid)
        if raw:
            try:
                normalize_clip(raw, dur, seg)
            except RuntimeError:
                slate(dur, seg)
        else:
            print("      (no clip found — using dark slate)")
            slate(dur, seg)
        segments.append(seg)
        scene_specs.append((n, t_cursor, dur, s.get("sound_effect", "")))
        t_cursor += dur

    save_used(used + this_reel)        # remember what this reel used

    # concat
    print("3/5 video — stitching scenes...")
    concat_list = WORK_DIR / "list.txt"
    concat_list.write_text("".join(f"file '{Path(s).name}'\n" for s in segments))
    base = str(WORK_DIR / "base.mp4")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
         "-c", "copy", base])

    # 3.5 SOUND EFFECTS ------------------------------------------------------
    print("3.5/5 sfx — matching sounds to scenes...")
    sfx_inputs: list[tuple[float, float, str]] = []
    for n, start, dur, query in scene_specs:
        if not query:
            continue
        path = sfx.find_sfx(query, str(WORK_DIR / f"sfx_{n:02d}.mp3"))
        if path:
            print(f"      scene {n}: {query!r} -> matched")
            sfx_inputs.append((start, dur, path))
    audio_name = Path(build_audio_mix(voice_mp3, sfx_inputs, str(WORK_DIR / "mix.mp3"))).name

    # 4. CAPTIONS ------------------------------------------------------------
    print("4/5 captions — rendering karaoke overlays...")
    overlays = captions.build_images(words, pkg.get("hook_text", ""), WORK_DIR)

    # 5. BURN ----------------------------------------------------------------
    print("5/5 burn — overlaying voice + captions...")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out_mp4 = str(OUTPUT_DIR / f"reel_{stamp}.mp4")

    # inputs: base video, mixed audio (voice + scene sfx), then caption PNGs
    cmd = ["ffmpeg", "-y", "-i", "base.mp4", "-i", audio_name]
    for ov in overlays:
        cmd += ["-loop", "1", "-i", Path(ov["png"]).name]

    # chain: overlay each PNG onto the running video, enabled only in its window
    prev = "[0:v]"
    parts = []
    for k, ov in enumerate(overlays):
        label = f"[v{k}]"
        parts.append(
            f"{prev}[{k + 2}:v]overlay=0:0:"
            f"enable='between(t,{ov['start']:.2f},{ov['end']:.2f})'{label}"
        )
        prev = label
    filtergraph = ";".join(parts)

    cmd += ["-filter_complex", filtergraph, "-map", prev, "-map", "1:a",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k", "-shortest", out_mp4]

    proc = subprocess.run(cmd, cwd=WORK_DIR, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"final burn failed:\n{proc.stderr[-1000:]}")

    print(f"\nDONE -> {out_mp4}")
    print("Open it and watch. Happy with the look? -> Phase 5 (publish with approval).")


if __name__ == "__main__":
    main()
