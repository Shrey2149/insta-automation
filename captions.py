"""Renders captions as transparent PNGs (Pillow), overlaid later by ffmpeg.

Why images instead of ffmpeg's subtitles/drawtext filters: this machine's ffmpeg
was built without libass or freetype, so those filters don't exist. Drawing text
with Pillow and using the always-available `overlay` filter is more portable and
gives full control over the karaoke look.

build_images() returns [{png, start, end}, ...] for the assembler to overlay.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FONT_BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_BOLD, size)


def _wrap(draw, text, font, max_w) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _draw(text, font_size, y_center, out_png,
          fill=(255, 255, 255, 255), stroke_w=9):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    font = _font(font_size)
    lines = _wrap(d, text, font, int(W * 0.86))
    line_h = font_size * 1.16
    y = y_center - (line_h * len(lines)) / 2
    for ln in lines:
        x = (W - d.textlength(ln, font=font)) / 2
        d.text((x, y), ln, font=font, fill=fill,
               stroke_width=stroke_w, stroke_fill=(0, 0, 0, 255))
        y += line_h
    img.save(out_png)


def build_images(words, hook_text, work_dir, hook_seconds: float = 1.6,
                 words_per_chunk: int = 3) -> list[dict]:
    work_dir = Path(work_dir)
    overlays: list[dict] = []

    # Hook: big, amber, upper-middle, first ~1.6s.
    if hook_text:
        p = work_dir / "cap_hook.png"
        _draw(hook_text.upper(), 104, int(H * 0.42), str(p),
              fill=(255, 214, 10, 255), stroke_w=11)
        overlays.append({"png": str(p), "start": 0.0, "end": hook_seconds})

    # Karaoke captions: small word groups, lower third, timed to the voice.
    idx, i = 0, 0
    while i < len(words):
        chunk = words[i:i + words_per_chunk]
        start = chunk[0][1]
        end = chunk[-1][2]
        if end <= start:
            end = start + 0.4
        text = " ".join(w[0] for w in chunk).upper()
        p = work_dir / f"cap_{idx:03d}.png"
        _draw(text, 80, int(H * 0.72), str(p))
        overlays.append({"png": str(p), "start": start, "end": end})
        idx += 1
        i += words_per_chunk

    return overlays
