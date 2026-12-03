"""Stage 4: storyboard durations -> subtitles.srt + subtitles.ass."""
from __future__ import annotations

import re
from pathlib import Path

from .config import Config, StageError
from .util import read_json

LINE_CHARS = 28
MAX_LINES = 2

ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,64,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,1,2,80,80,280,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def wrap_words(text: str, width: int = LINE_CHARS) -> list:
    """Greedy word wrap; never breaks inside a word."""
    lines, cur = [], ""
    for word in text.split():
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    if cur:
        lines.append(cur)
    return lines


def chunk_text(text: str) -> list:
    """Split text into chunks of at most MAX_LINES wrapped lines."""
    lines = wrap_words(text)
    return [lines[i : i + MAX_LINES] for i in range(0, len(lines), MAX_LINES)] or [[""]]


def fmt_srt_time(ms: int) -> str:
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, milli = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{milli:03d}"


def fmt_ass_time(ms: int) -> str:
    cs = round(ms / 10)
    h, rem = divmod(cs, 360_000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def build_cues(beats: list) -> list:
    """Return [(start_ms, end_ms, [lines])], contiguous across all beats."""
    cues = []
    cursor = 0.0  # seconds, cumulative
    prev_end_ms = 0
    for beat in beats:
        seconds = float(beat["seconds"])
        chunks = chunk_text(beat["narration"])
        weights = [max(1, sum(len(l) for l in c)) for c in chunks]
        total_w = sum(weights)
        t = cursor
        for chunk, w in zip(chunks, weights):
            span = seconds * w / total_w
            end_ms = round((t + span) * 1000)
            cues.append((prev_end_ms, end_ms, chunk))
            prev_end_ms = end_ms
            t += span
        cursor += seconds
    return cues


def write_srt(cues: list, path: Path) -> None:
    blocks = []
    for i, (start, end, lines) in enumerate(cues, start=1):
        blocks.append(f"{i}\n{fmt_srt_time(start)} --> {fmt_srt_time(end)}\n" + "\n".join(lines) + "\n")
    Path(path).write_text("\n".join(blocks), encoding="utf-8")


_TIME_RE = re.compile(r"(\d+):(\d+):(\d+),(\d+)\s*-->\s*(\d+):(\d+):(\d+),(\d+)")


def _ms(h, m, s, ms) -> int:
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms)


def srt_to_ass(srt_text: str) -> str:
    """Hand-rolled SRT to ASS conversion."""
    out = [ASS_HEADER.rstrip("\n")]
    for block in re.split(r"\n\s*\n", srt_text.strip()):
        rows = block.strip().splitlines()
        if len(rows) < 3:
            continue
        m = _TIME_RE.match(rows[1])
        if not m:
            continue
        start = _ms(*m.group(1, 2, 3, 4))
        end = _ms(*m.group(5, 6, 7, 8))
        text = "\\N".join(r.strip() for r in rows[2:]).replace("{", "(").replace("}", ")")
        out.append(f"Dialogue: 0,{fmt_ass_time(start)},{fmt_ass_time(end)},Default,,0,0,0,,{text}")
    return "\n".join(out) + "\n"


def run(run_dir: Path, cfg: Config) -> dict:
    run_dir = Path(run_dir)
    try:
        beats = read_json(run_dir / "storyboard.json")
    except (OSError, ValueError) as exc:
        raise StageError("subtitles", f"cannot read storyboard.json: {exc}")
    for beat in beats:
        if not beat.get("seconds"):
            raise StageError("subtitles", f"beat {beat.get('index')} has no measured seconds (run tts first)")
    cues = build_cues(beats)
    write_srt(cues, run_dir / "subtitles.srt")
    srt_text = (run_dir / "subtitles.srt").read_text(encoding="utf-8")
    (run_dir / "subtitles.ass").write_text(srt_to_ass(srt_text), encoding="utf-8")
    return {"cues": len(cues), "end_ms": cues[-1][1] if cues else 0}


if __name__ == "__main__":
    from .util import stage_cli

    stage_cli("subtitles", run, "Re-run stage 4 from storyboard.json")
