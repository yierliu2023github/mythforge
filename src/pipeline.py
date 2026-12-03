"""CLI orchestrator: python -m src.pipeline --theme "..." [--run-dir DIR]."""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from . import (  # noqa: F401  (package import keeps stage modules importable)
    publish_stage,
    render_stage,
    script_stage,
    storyboard_stage,
    subtitle_stage,
    thumbnail_stage,
    tts_stage,
)
from .config import Config, StageError, load_config, require_llm
from .util import add_warning, read_json, update_status, write_json

STAGES = [
    ("script", script_stage),
    ("storyboard", storyboard_stage),
    ("tts", tts_stage),
    ("subtitles", subtitle_stage),
    ("render", render_stage),
    ("publish", publish_stage),
    ("thumbnail", thumbnail_stage),
]
# These stages run by default but a failure only records a warning.
NON_BLOCKING = {"thumbnail"}
STAGE_NAMES = [n for n, _ in STAGES]


def slugify(theme: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", theme.lower()).strip("-")[:40].strip("-")
    if not slug:
        return "myth-" + hashlib.sha1(theme.encode("utf-8")).hexdigest()[:6]
    return slug


def make_run_id(theme: str, now: datetime | None = None) -> str:
    now = now or datetime.now()
    return f"{now:%Y%m%d-%H%M%S}-{slugify(theme)}"


def run_pipeline(theme: str, run_dir: Path, cfg: Config, from_stage: str = "script") -> int:
    run_dir.mkdir(parents=True, exist_ok=True)
    timings: dict = {}
    if (run_dir / "status.json").is_file():
        timings = dict(read_json(run_dir / "status.json").get("timings", {}))
    update_status(run_dir, status="running", theme=theme, run_id=run_dir.name,
                  failed_stage=None, error=None, timings=timings)
    wall = time.time()
    for name, mod in STAGES[STAGE_NAMES.index(from_stage):]:
        start = time.time()
        update_status(run_dir, current_stage=name)
        try:
            if name == "script":
                mod.run(run_dir, cfg, theme)
            else:
                mod.run(run_dir, cfg)
        except StageError as exc:
            timings[name] = round(time.time() - start, 2)
            if name in NON_BLOCKING:
                add_warning(run_dir, f"{name} stage skipped: {exc.message}")
                update_status(run_dir, timings=timings)
                print(f"[{name}] skipped (non-blocking): {exc.message}")
                continue
            update_status(run_dir, status="failed", failed_stage=exc.stage,
                          error=exc.message, timings=timings)
            print(f"[{name}] FAILED: {exc.message}")
            print(f"Run folder (partial artifacts kept): {run_dir}")
            return 3
        except Exception as exc:  # unexpected: keep status.json truthful
            timings[name] = round(time.time() - start, 2)
            msg = f"unexpected {type(exc).__name__}: {str(exc)[:300]}"
            if name in NON_BLOCKING:
                add_warning(run_dir, f"{name} stage skipped: {msg}")
                update_status(run_dir, timings=timings)
                print(f"[{name}] skipped (non-blocking): {msg}")
                continue
            update_status(run_dir, status="failed", failed_stage=name,
                          error=msg, timings=timings)
            print(f"[{name}] FAILED: {msg}")
            print(f"Run folder (partial artifacts kept): {run_dir}")
            return 3
        timings[name] = round(time.time() - start, 2)
        update_status(run_dir, timings=timings)
        print(f"[{name}] ok ({timings[name]:.1f}s)")
    total = round(time.time() - wall, 2)
    update_status(run_dir, status="done", current_stage=None, total_seconds=total, timings=timings)
    print(f"Done in {total:.1f}s. Run folder: {run_dir}")
    for f in ("final.mp4", "publish_pack.md", "thumbnail.png"):
        if (run_dir / f).is_file():
            print(f"  {run_dir / f}")
    return 0


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.pipeline",
                                     description="MythForge: one theme in, one short video package out.")
    parser.add_argument("--theme", help="myth theme, Chinese or English")
    parser.add_argument("--run-dir", help="existing run folder to resume/re-run into")
    parser.add_argument("--from-stage", choices=STAGE_NAMES, default="script",
                        help="with --run-dir: first stage to execute (default: script)")
    parser.add_argument("--env", default=".env", help="path to .env (default: .env)")
    args = parser.parse_args(argv)

    cfg = load_config(Path(args.env))
    theme = (args.theme or "").strip()
    run_dir = Path(args.run_dir) if args.run_dir else None
    if run_dir:
        if not run_dir.is_dir():
            print(f"usage error: run dir not found: {run_dir}", file=sys.stderr)
            return 2
        if not theme:
            try:
                theme = read_json(run_dir / "input.json")["theme"]
            except (OSError, KeyError, ValueError):
                print("usage error: --theme required (no input.json in run dir)", file=sys.stderr)
                return 2
    if not theme:
        print("usage error: --theme must be a non-empty string", file=sys.stderr)
        return 2
    if STAGE_NAMES.index(args.from_stage) <= STAGE_NAMES.index("storyboard"):
        try:
            if args.from_stage == "script":
                require_llm(cfg)  # fail before creating any run folder
        except StageError as exc:
            print(f"[{exc.stage}] FAILED: {exc.message}")
            return 3
    if run_dir is None:
        run_dir = Path(cfg.output_root) / make_run_id(theme)
    return run_pipeline(theme, run_dir, cfg, args.from_stage)


if __name__ == "__main__":
    sys.exit(main())
