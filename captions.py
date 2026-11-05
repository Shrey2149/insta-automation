"""Renders captions as transparent PNGs (Pillow), overlaid later by ffmpeg.

Why images instead of ffmpeg's subtitles/drawtext filters: this machine's ffmpeg
was built without libass or freetype, so those filters don't exist. Drawing text
with Pillow and using the always-available `overlay` filter is more portable and
gives full control over the karaoke look.

build_images() returns [{png, start, end}, ...] for the assembler to overlay.
"""
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FONT_BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_BOLD, size)


def _wrap(draw, text, font, max_w) -> list[str]:
    lines, cur = [], ""
    for word in text.split(" "):   # not split(): that would break on "8 PM"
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


_NUMS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
         "seven": "7", "eight": "8", "nine": "9", "ten": "10", "eleven": "11",
         "twelve": "12"}
_TIME_NUM = re.compile(r"^(\d{1,2}(:\d{2})?|" + "|".join(_NUMS) + r")$", re.I)
_AMPM = re.compile(r"^([ap])\.?m\.?(\W*)$", re.I)      # "pm", "p.m.", "PM,"
_M = re.compile(r"^m(\W*)$", re.I)                       # the "m," of a split "p m,"


def _merge_times(words):
    """Turn a spoken time into one caption word: "eight p m," -> "8 PM,".

    Scripts spell times out ("p m") so the voice reads them right, but word by
    word the chunker could put "P" and "M" on different captions.
    """
    out, i = [], 0
    while i < len(words):
        w = words[i]
        nxt = words[i + 1][0] if i + 1 < len(words) else ""
        nxt2 = words[i + 2][0] if i + 2 < len(words) else ""
        letter = tail = None
        if _TIME_NUM.match(w[0]):
            if m := _AMPM.match(nxt):
                letter, tail, last = m.group(1), m.group(2), i + 1
            elif nxt.lower() in ("a", "p") and (m := _M.match(nxt2)):
                letter, tail, last = nxt, m.group(1), i + 2
        if letter:
            num = _NUMS.get(w[0].lower(), w[0])
            # non-breaking space so _wrap never splits "8" / "PM" across lines
            out.append((f"{num} {letter.upper()}M{tail}", w[1], words[last][2]))
            i = last + 1
        else:
            out.append(w)
            i += 1
    return out


def _ends_sentence(w) -> bool:
    return w[0].rstrip('"\'').endswith((".", "!", "?"))


def _chunk_words(words, words_per_chunk):
    """Group words into caption chunks, never crossing a sentence boundary.

    A chunk closes at `words_per_chunk` words OR as soon as a word ends a
    sentence (. ! ?), so one caption never mixes the tail of one sentence with
    the head of the next. A lone last word of a sentence ("OUT.") joins the
    chunk before it instead of flashing on screen by itself.
    """
    chunks, chunk = [], []
    for w in _merge_times(words):
        chunk.append(w)
        if len(chunk) >= words_per_chunk or _ends_sentence(w):
            if (len(chunk) == 1 and _ends_sentence(w) and chunks
                    and not _ends_sentence(chunks[-1][-1])):
                chunks[-1].append(w)
            else:
                chunks.append(chunk)
            chunk = []
    if chunk:
        chunks.append(chunk)
    return chunks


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
    for idx, chunk in enumerate(_chunk_words(words, words_per_chunk)):
        start = chunk[0][1]
        end = chunk[-1][2]
        if end <= start:
            end = start + 0.4
        text = " ".join(w[0] for w in chunk).upper()
        p = work_dir / f"cap_{idx:03d}.png"
        _draw(text, 80, int(H * 0.72), str(p))
        overlays.append({"png": str(p), "start": start, "end": end})

    return overlays


if __name__ == "__main__":  # self-check: no chunk crosses a sentence boundary
    w = [(t, 0, 0) for t in
         "Lock your group inside a mystery. Gather eight to twelve friends now!".split()]
    cs = _chunk_words(w, 3)
    for c in cs:
        assert all(not x[0].rstrip('"\'').endswith((".", "!", "?")) for x in c[:-1]), c
        assert len(c) <= 4, c
    assert [x[0] for x in cs[0]] == ["Lock", "your", "group"]
    assert [x[0] for x in cs[1]] == ["inside", "a", "mystery."]   # closes at the period
    assert [x[0] for x in cs[2]] == ["Gather", "eight", "to"]

    def texts(s):
        return [" ".join(x[0] for x in c) for c in
                _chunk_words([(t, i, i + 1) for i, t in enumerate(s.split())], 3)]
    assert texts("By eight p m, roles are handed out.") == ["By 8\u00a0PM, roles", "are handed out."]
    assert texts("Hunt until two a m tonight.") == ["Hunt until 2\u00a0AM tonight."]
    assert texts("Meet at 6:30 p.m. sharp.") == ["Meet at 6:30\u00a0PM sharp."]
    assert texts("Roles are handed out.") == ["Roles are handed out."]   # no lone "OUT."
    assert texts("Gather a mob.") == ["Gather a mob."]                   # article "a" untouched
    assert _merge_times([("two", 1.0, 1.5), ("a", 1.5, 1.7), ("m", 1.7, 2.0)]) == \
        [("2\u00a0AM", 1.0, 2.0)]                                             # timing spans all three
    print("ok", [[x[0] for x in c] for c in cs])
    from PIL import Image as _I
    _d = ImageDraw.Draw(_I.new("RGB", (1, 1)))
    assert _wrap(_d, "AT 8 PM, SECRET CHARACTER", _font(80), 420)[0].endswith("8 PM,")
