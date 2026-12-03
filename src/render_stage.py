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


MUSIC_BED_DB = -24.0  # pad level relative to narration RMS
MUSIC_FADE_S = 1.5
# Slow pentatonic-flavoured chord roots (Hz): D3, C3, F3, G3 — one chord
# crossfades into the next across the whole narration.
_PAD_ROOTS = [146.83, 130.81, 174.61, 196.00]


def _synth_pad(seconds: float, sr: int):
    """Warm sine-pad: root+fifth+octave per chord, slow crossfades (numpy)."""
    import numpy as np

    n = max(1, int(seconds * sr))
    t = np.arange(n, dtype=np.float64) / sr
    pad = np.zeros(n, dtype=np.float64)
    edges = np.linspace(0, n, len(_PAD_ROOTS) + 1).astype(int)
    for ci, root in enumerate(_PAD_ROOTS):
        seg = np.zeros(n, dtype=np.float64)
        for ratio, amp in ((1.0, 0.55), (1.5, 0.30), (2.0, 0.22), (3.0, 0.08)):
            seg += amp * np.sin(2 * np.pi * root * ratio * t + ci * 1.7)
        env = np.zeros(n, dtype=np.float64)
        a, b = edges[ci], edges[ci + 1]
        env[a:b] = 1.0
        fade = max(1, int(2.0 * sr))
        if a > 0:
            env[max(0, a - fade):a] = np.linspace(0, 1, a - max(0, a - fade))
        if b < n:
            env[b:min(n, b + fade)] = np.linspace(1, 0, min(n, b + fade) - b)
        pad += seg * env * (0.9 + 0.1 * np.sin(2 * np.pi * 0.07 * t + ci))
    return pad


def mix_music_bed(narration: Path, out: Path) -> bool:
    """Mix a synthesized ambient pad under the narration at MUSIC_BED_DB.

    Returns True on success. Any problem (no numpy, unreadable wav, ...)
    returns False and the caller falls back to the plain narration, so a
    missing music bed never fails a render.
    """
    import wave

    try:
        import numpy as np

        with wave.open(str(narration), "rb") as w:
            channels, width, sr, nframes = (
                w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            )
            raw = w.readframes(nframes)
        if width != 2 or nframes == 0:
            return False
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
        audio = audio.reshape(-1, channels)
        mono = audio.mean(axis=1)
        rms = float(np.sqrt(np.mean(mono ** 2))) or 0.05
        pad = _synth_pad(nframes / sr, sr)
        pad_rms = float(np.sqrt(np.mean(pad ** 2))) or 1.0
        pad *= (rms * 10 ** (MUSIC_BED_DB / 20.0)) / pad_rms
        fade = min(int(MUSIC_FADE_S * sr), len(pad) // 2)
        if fade > 0:
            pad[:fade] *= np.linspace(0, 1, fade)
            pad[-fade:] *= np.linspace(1, 0, fade)
        mixed = audio + pad[:, None]
        peak = float(np.max(np.abs(mixed)))
        if peak > 0.99:
            mixed *= 0.99 / peak
        pcm = (mixed * 32767).astype(np.int16)
        with wave.open(str(out), "wb") as w:
            w.setnchannels(channels)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(pcm.tobytes())
        return True
    except Exception:
        return False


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
    #    Frame priority: a per-beat frame already in frames/ (e.g. a generated
    #    watercolor illustration placed there before the render) wins over the
    #    shared assets cycle, which wins over the placeholder generator.
    concat_lines = []
    for i, b in enumerate(beats):
        n = b["index"]
        beat_frame = frames_dir / f"frame_{n:02d}.png"
        if beat_frame.is_file():
            frame = beat_frame
        elif images:
            frame = images[i % len(images)]
        else:
            frame = beat_frame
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

    # 2b. ambient music bed under the narration (falls back to plain narration)
    mixed = run_dir / "narration_mixed.wav"
    has_bed = mix_music_bed(narration, mixed)
    audio_in = mixed if has_bed else narration

    # 3. concat video, burn ASS (ass filter, never subtitles on SRT), final encode.
    #    cwd=run_dir with a relative name avoids filter-path escaping.
    final = run_dir / "final.mp4"
    ffmpeg([
        "-f", "concat", "-safe", "0", "-i", str(seg_dir / "video.txt"),
        "-i", str(audio_in),
        "-vf", "ass=subtitles.ass", "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
        str(final),
    ], cwd=run_dir)

    result = verify(final, sum(b["seconds"] for b in beats))
    result["music_bed"] = has_bed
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
