"""Stage 3: storyboard beats -> audio/beat_NN.wav + measured durations."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .config import Config, StageError
from .util import ffprobe_duration, read_json, require_binary, write_json

TTS_TIMEOUT_S = 120

# Candidate CLI shapes, tried in order. Each builds an argv from (bin, text, out).
FORMS = {
    "flags": lambda b, t, o: [b, "--text", t, "--out", str(o)],
    "positional": lambda b, t, o: [b, t, str(o)],
    "o_flag": lambda b, t, o: [b, "-o", str(o), t],
}


def _cache_path(cfg: Config) -> Path:
    return Path(cfg.output_root) / ".tts_form"


def _try(form: str, text: str, out_path: Path, cfg: Config) -> bool:
    if out_path.exists():
        out_path.unlink()
    try:
        proc = subprocess.run(
            FORMS[form](cfg.tts_bin, text, out_path),
            capture_output=True,
            text=True,
            timeout=TTS_TIMEOUT_S,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 0


def synthesize(text: str, out_path: Path, cfg: Config) -> None:
    """Synthesize one utterance. The ONLY place that knows the TTS CLI."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if not (Path(cfg.tts_bin).is_file() or shutil.which(cfg.tts_bin)):
        raise StageError("tts", f"TTS binary not found: {cfg.tts_bin}")
    cache = _cache_path(cfg)
    cached = cache.read_text(encoding="utf-8").strip() if cache.is_file() else ""
    order = ([cached] if cached in FORMS else []) + [f for f in FORMS if f != cached]
    for form in order:
        if _try(form, text, out_path, cfg):
            if form != cached:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(form + "\n", encoding="utf-8")
            return
    raise StageError("tts", "no known CLI form produced audio (tried: " + ", ".join(order) + ")")


def run(run_dir: Path, cfg: Config) -> dict:
    run_dir = Path(run_dir)
    if not (Path(cfg.tts_bin).is_file() or shutil.which(cfg.tts_bin)):
        raise StageError("tts", f"TTS binary not found: {cfg.tts_bin}")
    require_binary("tts", "ffprobe")
    try:
        beats = read_json(run_dir / "storyboard.json")
    except (OSError, ValueError) as exc:
        raise StageError("tts", f"cannot read storyboard.json: {exc}")
    audio_dir = run_dir / "audio"
    audio_dir.mkdir(exist_ok=True)
    total = 0.0
    for beat in beats:
        n = beat["index"]
        out = audio_dir / f"beat_{n:02d}.wav"
        last_error = ""
        for attempt in range(2):  # one retry per beat
            try:
                synthesize(beat["narration"], out, cfg)
                seconds = ffprobe_duration("tts", out)
                if seconds <= 0:
                    raise StageError("tts", "zero-length audio")
                beat["seconds"] = seconds
                break
            except StageError as exc:
                last_error = exc.message
        else:
            raise StageError("tts", f"beat {n} failed: {last_error}")
        total += beat["seconds"]
    write_json(run_dir / "storyboard.json", beats)
    return {"beats": len(beats), "total_seconds": round(total, 2)}


if __name__ == "__main__":
    from .util import stage_cli

    stage_cli("tts", run, "Re-run stage 3 from storyboard.json")
