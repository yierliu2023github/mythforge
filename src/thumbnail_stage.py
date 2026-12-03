"""Stage 7 (optional): cover thumbnail.png from the run's hero frame.

Takes the storyboard's most dramatic beat frame (the twist, else the
hook), overlays the English script title and the series line, and writes
output/<run_id>/thumbnail.png at 1080x1920. The pipeline treats this
stage as non-blocking: a thumbnail failure never fails a run.
"""
from __future__ import annotations

from pathlib import Path

from .config import Config, StageError
from .render_stage import IMAGE_EXTS, asset_images
from .util import read_json, update_status

W, H = 1080, 1920
SERIES_LINE = "Chinese Myth in 60 Seconds"
GOLD = (217, 164, 65)
FONT_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]
FONT_CJK_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def _font_path(text: str) -> str:
    candidates = FONT_CJK_CANDIDATES + FONT_BOLD_CANDIDATES if _has_cjk(text) \
        else FONT_BOLD_CANDIDATES + FONT_CJK_CANDIDATES
    for p in candidates:
        if Path(p).is_file():
            return p
    raise StageError("thumbnail", "no usable bold font found")


def pick_base_frame(run_dir: Path, cfg: Config) -> Path:
    """Hero frame: the twist beat's frame, else the first beat's frame."""
    frames_dir = run_dir / "frames"
    try:
        beats = read_json(run_dir / "storyboard.json")
    except (OSError, ValueError):
        beats = []
    wanted = []
    for role in ("twist", "hook"):
        wanted += [b["index"] for b in beats if b.get("role") == role]
    if beats:
        wanted.append(beats[0]["index"])
    for idx in wanted:
        p = frames_dir / f"frame_{idx:02d}.png"
        if p.is_file():
            return p
    existing = sorted(frames_dir.glob("frame_*.png")) if frames_dir.is_dir() else []
    if existing:
        return existing[0]
    images = asset_images(cfg)
    if images:
        return images[0]
    raise StageError("thumbnail", "no frame image available (run render first)")


def run(run_dir: Path, cfg: Config) -> dict:
    run_dir = Path(run_dir).resolve()
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        raise StageError("thumbnail", "Pillow (PIL) is not installed")
    try:
        script = read_json(run_dir / "script.json")
        title = (script.get("title") or "").strip()
    except (OSError, ValueError, AttributeError):
        title = ""
    if not title:
        try:
            title = str(read_json(run_dir / "input.json").get("theme", "")).strip()
        except (OSError, ValueError, AttributeError):
            title = ""
    if not title:
        raise StageError("thumbnail", "no title available (script.json/input.json)")

    base_path = pick_base_frame(run_dir, cfg)
    try:
        img = Image.open(base_path).convert("RGB")
        # center-crop to 9:16, then resize to the delivery size
        target_ratio = W / H
        ratio = img.width / img.height
        if ratio > target_ratio:
            nw = int(img.height * target_ratio)
            x0 = (img.width - nw) // 2
            img = img.crop((x0, 0, x0 + nw, img.height))
        else:
            nh = int(img.width / target_ratio)
            y0 = (img.height - nh) // 2
            img = img.crop((0, y0, img.width, y0 + nh))
        img = img.resize((W, H), Image.LANCZOS)

        # darken the lower 45% with a gradient so the type stays legible
        overlay = Image.new("L", (1, H), 0)
        for y in range(H):
            t = max(0.0, (y - H * 0.55) / (H * 0.45))
            overlay.putpixel((0, y), int(200 * t * t))
        black = Image.new("RGB", (W, H), (0, 0, 0))
        img = Image.composite(black, img, overlay.resize((W, H)))

        draw = ImageDraw.Draw(img)
        font_path = _font_path(title + SERIES_LINE)

        def fit_title(text: str):
            for size in range(104, 40, -4):
                font = ImageFont.truetype(font_path, size)
                words, lines, cur = text.split(), [], ""
                for w_ in words:
                    trial = f"{cur} {w_}".strip()
                    if draw.textlength(trial, font=font) <= W - 120:
                        cur = trial
                    else:
                        lines.append(cur)
                        cur = w_
                if cur:
                    lines.append(cur)
                if len(lines) <= 3:
                    return font, lines
            return font, lines

        title_font, lines = fit_title(title)
        series_font = ImageFont.truetype(font_path, 42)
        line_h = int(title_font.size * 1.18)
        block_h = line_h * len(lines) + 26 + 54  # title + gap + series line
        y = H - 150 - block_h
        draw.text((62, y), SERIES_LINE.upper(), font=series_font, fill=GOLD,
                  stroke_width=2, stroke_fill=(0, 0, 0))
        y += 54 + 26
        for line in lines:
            draw.text((60, y), line, font=title_font, fill=(255, 255, 255),
                      stroke_width=4, stroke_fill=(0, 0, 0))
            y += line_h
    except StageError:
        raise
    except Exception as exc:
        raise StageError("thumbnail", f"compose failed: {str(exc)[:200]}")

    out = run_dir / "thumbnail.png"
    img.save(out, format="PNG")
    result = {"thumbnail": "thumbnail.png", "base_frame": base_path.name, "title": title}
    update_status(run_dir, thumbnail=result)
    return result


if __name__ == "__main__":
    from .util import stage_cli

    stage_cli("thumbnail", run, "Build the cover thumbnail from existing artifacts")
