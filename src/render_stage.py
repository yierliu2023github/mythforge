"""Stage 5: frames + narration + ASS subtitles -> final.mp4 (+ ffprobe verify)."""
from __future__ import annotations

import subprocess
from pathlib import Path

from .config import Config, StageError
from .subtitle_stage import wrap_words
from .util import ffprobe_json, read_json, require_binary, update_status

W, H, FPS = 1080, 1920, 30
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
BG_COLOR = "0x2b4a67"
DURATION_TOLERANCE_S = 2.0


def ffmpeg(cmd: list, cwd: Path | None = None) -> None:
    full = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *cmd]
    proc = subprocess.run(full, capture_output=True, text=True, cwd=cwd)
    if proc.returncode != 0:
        raise StageError("render", "ffmpeg failed: " + proc.stderr.strip()[-400:])


def asset_images(cfg: Config) -> list:
    d = Path(cfg.assets_dir)
    if not d.is_dir():
        return []
    return sorted(p for p in d.iterdir() if p.suffix.lower() in IMAGE_EXTS)


FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "C:/Windows/Fonts/arial.ttf",
]


def make_frame(beat: dict, out: Path, work: Path) -> None:
    """Placeholder frame: solid color + beat number and visual phrase."""
    phrase = beat.get("visual", "").split(":", 1)[-1].strip()
    text = f"{beat['index']}\n\n" + "\n".join(wrap_words(phrase, 24)[:8])
    textfile = work / f"frame_{beat['index']:02d}.txt"
    textfile.write_text(text, encoding="utf-8")
    font = next((p for p in FONT_CANDIDATES if Path(p).is_file()), None)
    fontopt = f"fontfile={font}:" if font else ""
    vf = (
        f"drawtext={fontopt}expansion=none:textfile={textfile.as_posix()}:fontcolor=white:fontsize=56:"
        f"line_spacing=14:x=(w-text_w)/2:y=(h-text_h)/2:borderw=3:bordercolor=black"
    )
    ffmpeg(["-f", "lavfi", "-i", f"color=c={BG_COLOR}:s={W}x{H}", "-vf", vf, "-frames:v", "1", str(out)])


def run(run_dir: Path, cfg: Config) -> dict:
    run_dir = Path(run_dir).resolve()
    require_binary("render", "ffmpeg")
    require_binary("render", "ffprobe")
    try:
        beats = read_json(run_dir / "storyboard.json")
    except (OSError, ValueError) as exc:
        raise StageError("render", f"cannot read storyboard.json: {exc}")
    for b in beats:
        if not b.get("seconds"):
            raise StageError("render", f"beat {b['index']} has no seconds (run tts first)")
        if not (run_dir / "audio" / f"beat_{b['index']:02d}.wav").is_file():
            raise StageError("render", f"missing audio for beat {b['index']}")
    if not (run_dir / "subtitles.ass").is_file():
        raise StageError("render", "subtitles.ass missing (run subtitles first)")

    frames_dir = run_dir / "frames"
    seg_dir = run_dir / "segments"
    frames_dir.mkdir(exist_ok=True)
    seg_dir.mkdir(exist_ok=True)
    images = asset_images(cfg)

    # 1. one frame + one video-only segment per beat
    concat_lines = []
    for i, b in enumerate(beats):
        n = b["index"]
        if images:
            frame = images[i % len(images)]
        else:
            frame = frames_dir / f"frame_{n:02d}.png"
            make_frame(b, frame, frames_dir)
        seg = seg_dir / f"seg_{n:02d}.mp4"
        scale = (
            f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
            f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color={BG_COLOR},setsar=1,format=yuv420p"
        )
        ffmpeg([
            "-loop", "1", "-framerate", str(FPS), "-i", str(frame),
            "-t", f"{b['seconds']:.2f}", "-vf", scale, "-r", str(FPS),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-an", str(seg),
        ])
        concat_lines.append(f"file '{seg.as_posix()}'")
    (seg_dir / "video.txt").write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

    # 2. narration audio: concatenation of per-beat wavs
    audio_list = []
    for b in beats:
        wav = run_dir / "audio" / f"beat_{b['index']:02d}.wav"
        audio_list.append(f"file '{wav.as_posix()}'")
    (seg_dir / "audio.txt").write_text("\n".join(audio_list) + "\n", encoding="utf-8")
    narration = run_dir / "narration.wav"
    ffmpeg(["-f", "concat", "-safe", "0", "-i", str(seg_dir / "audio.txt"),
            "-c:a", "pcm_s16le", str(narration)])

    # 3. concat video, burn ASS (ass filter, never subtitles on SRT), final encode.
    #    cwd=run_dir with a relative name avoids filter-path escaping.
    final = run_dir / "final.mp4"
    ffmpeg([
        "-f", "concat", "-safe", "0", "-i", str(seg_dir / "video.txt"),
        "-i", str(narration),
        "-vf", "ass=subtitles.ass", "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
        str(final),
    ], cwd=run_dir)

    result = verify(final, sum(b["seconds"] for b in beats))
    update_status(run_dir, render_verify=result)
    if not result["ok"]:
        raise StageError("render", "verification failed: " + "; ".join(result["problems"]))
    return result


def verify(final: Path, expected_seconds: float) -> dict:
    data = ffprobe_json(
        "render", final, ["-show_entries", "stream=codec_type,width,height:format=duration"]
    )
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    has_audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
    duration = float(data.get("format", {}).get("duration", 0) or 0)
    problems = []
    if (video.get("width"), video.get("height")) != (W, H):
        problems.append(f"resolution {video.get('width')}x{video.get('height')} != {W}x{H}")
    if abs(duration - expected_seconds) > DURATION_TOLERANCE_S:
        problems.append(f"duration {duration:.2f}s vs expected {expected_seconds:.2f}s")
    if not has_audio:
        problems.append("no audio stream")
    return {
        "ok": not problems,
        "width": video.get("width"),
        "height": video.get("height"),
        "duration": round(duration, 2),
        "expected_duration": round(expected_seconds, 2),
        "problems": problems,
    }


if __name__ == "__main__":
    from .util import stage_cli

    stage_cli("render", run, "Re-run stage 5 from existing artifacts")
