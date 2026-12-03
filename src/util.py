"""Small shared helpers: JSON IO, status.json, ffprobe, stage CLI."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from .config import Config, StageError, load_config


def read_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path, data) -> None:
    Path(path).write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def update_status(run_dir: Path, **fields) -> dict:
    """Merge fields into status.json (shallow) and return the result."""
    path = Path(run_dir) / "status.json"
    status = read_json(path) if path.is_file() else {}
    status.update(fields)
    status["updated_at"] = datetime.now().isoformat(timespec="seconds")
    write_json(path, status)
    return status


def add_warning(run_dir: Path, message: str) -> None:
    path = Path(run_dir) / "status.json"
    status = read_json(path) if path.is_file() else {}
    warnings = status.get("warnings", [])
    warnings.append(message)
    update_status(run_dir, warnings=warnings)


def require_binary(stage: str, name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise StageError(stage, f"{name} not found on PATH")
    return found


def ffprobe_json(stage: str, path: Path, entries: list) -> dict:
    """Run ffprobe on path and return parsed JSON for the given -show args."""
    require_binary(stage, "ffprobe")
    cmd = ["ffprobe", "-v", "error", *entries, "-of", "json", str(path)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise StageError(stage, f"ffprobe failed on {path}: {proc.stderr.strip()[:300]}")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise StageError(stage, f"ffprobe returned invalid JSON: {exc}")


def ffprobe_duration(stage: str, path: Path) -> float:
    data = ffprobe_json(stage, path, ["-show_entries", "format=duration"])
    try:
        return round(float(data["format"]["duration"]), 2)
    except (KeyError, ValueError, TypeError):
        raise StageError(stage, f"cannot read duration of {path}")


def stage_cli(stage: str, run_fn, description: str, needs_theme: bool = False) -> None:
    """Standalone entry point shared by stages: --run-dir [--env]."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--run-dir", required=True, help="existing output/<run_id> folder")
    parser.add_argument("--env", default=".env", help="path to .env (default: .env)")
    args = parser.parse_args()
    run_dir = Path(args.run_dir)
    if not run_dir.is_dir():
        print(f"[{stage}] FAILED: run dir not found: {run_dir}")
        sys.exit(2)
    cfg: Config = load_config(Path(args.env))
    start = time.time()
    try:
        run_fn(run_dir, cfg)
    except StageError as exc:
        update_status(run_dir, status="failed", failed_stage=exc.stage, error=exc.message)
        print(f"[{exc.stage}] FAILED: {exc.message}")
        sys.exit(3)
    except Exception as exc:
        msg = f"unexpected {type(exc).__name__}: {str(exc)[:300]}"
        update_status(run_dir, status="failed", failed_stage=stage, error=msg)
        print(f"[{stage}] FAILED: {msg}")
        sys.exit(3)
    print(f"[{stage}] ok ({time.time() - start:.1f}s)")
