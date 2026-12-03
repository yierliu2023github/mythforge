"""Stage 1: theme -> input.json, script.json, script.txt."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .config import Config, StageError, require_llm
from .llm_client import chat_json
from .prompts import BEAT_ROLES, SCRIPT_SYSTEM, SCRIPT_USER
from .util import add_warning, write_json

SCHEMA_HINT = (
    '{"title": str, "hook": str, "beats": [{"role": str, "text": str}], '
    '"closing_question": str}'
)


def validate_script(script) -> list:
    """Validate structure and role order; return list of warnings."""
    if not isinstance(script, dict):
        raise StageError("script", "LLM output is not a JSON object")
    for key in ("title", "beats", "closing_question"):
        if key not in script:
            raise StageError("script", f"script JSON missing key: {key}")
    if not isinstance(script["closing_question"], str):
        raise StageError("script", "closing_question must be a string")
    if not isinstance(script["title"], str):
        raise StageError("script", "title must be a string")
    beats = script["beats"]
    if not isinstance(beats, list) or not beats:
        raise StageError("script", "script JSON has no beats")
    last = -1
    seen = set()
    for i, beat in enumerate(beats):
        if (not isinstance(beat, dict) or not isinstance(beat.get("text"), str)
                or not beat["text"].strip()):
            raise StageError("script", f"beat {i} has no text string")
        role = beat.get("role")
        if not isinstance(role, str) or role not in BEAT_ROLES:
            raise StageError("script", f"beat {i} has unknown role: {role!r}")
        idx = BEAT_ROLES.index(role)
        if idx < last:
            raise StageError("script", f"beat {i} role {role!r} is out of order")
        last = idx
        seen.add(role)
    missing = [r for r in BEAT_ROLES if r not in seen]
    if missing:
        raise StageError("script", "missing beat roles: " + ", ".join(missing))
    if not str(script.get("hook", "")).strip():
        script["hook"] = beats[0]["text"]
    warnings = []
    words = len(" ".join(b["text"] for b in beats).split())
    if words < 120 or words > 240:
        warnings.append(f"script word count {words} outside soft bounds 120-240")
    return warnings


def run(run_dir: Path, cfg: Config, theme: str | None = None) -> dict:
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    theme_given = theme is not None
    if theme is None:
        from .util import read_json

        try:
            theme = read_json(run_dir / "input.json")["theme"]
        except (OSError, KeyError, ValueError):
            raise StageError("script", "no theme given and no readable input.json")
    require_llm(cfg)
    input_path = run_dir / "input.json"
    if theme_given or not input_path.exists():
        write_json(input_path, {"theme": theme, "started_at": datetime.now().isoformat(timespec="seconds")})
    messages = [
        {"role": "system", "content": SCRIPT_SYSTEM},
        {"role": "user", "content": SCRIPT_USER(theme)},
    ]
    try:
        script = chat_json(messages, cfg, SCHEMA_HINT)
    except StageError as exc:
        if exc.stage == "config":
            raise
        raise StageError("script", exc.message)
    warnings = validate_script(script)
    for w in warnings:
        add_warning(run_dir, w)
        print(f"[script] warning: {w}")
    write_json(run_dir / "script.json", script)
    (run_dir / "script.txt").write_text(
        " ".join(b["text"].strip() for b in script["beats"]) + "\n", encoding="utf-8"
    )
    return {"script": script, "warnings": warnings}


if __name__ == "__main__":
    from .util import stage_cli

    stage_cli("script", run, "Re-run stage 1 (needs input.json in the run dir)")
