"""Stage 2: script.json -> storyboard.json (12-16 beats)."""
from __future__ import annotations

import re
from pathlib import Path

from .config import Config, StageError
from .llm_client import chat_json
from .prompts import STORYBOARD_ASSIST_SYSTEM
from .util import read_json, write_json

MIN_BEATS = 12
MAX_BEATS = 16
STYLE_PREFIX = "Watercolor storybook illustration: "
SPEECH_WPS = 2.5

_SENTENCE_RE = re.compile(r"[^.!?]+[.!?]+[\"')\]]*|[^.!?]+$")

ROLE_SCENE = {
    "hook": "a modern viewer's everyday moment",
    "want": "the protagonist's great desire",
    "obstacle": "a looming obstacle",
    "escalation": "the trouble growing worse",
    "twist": "a sudden reversal",
    "near_success_failure": "success slipping away",
    "choice_with_cost": "a costly choice",
    "concrete_ending": "a single quiet closing image",
}


def split_sentences(text: str) -> list:
    return [s.strip() for s in _SENTENCE_RE.findall(text) if s.strip()]


def make_visual(role: str, sentence: str) -> str:
    """Role scene phrase plus the first clause of the sentence."""
    clause = re.split(r"[,;:]", sentence, maxsplit=1)[0].strip().rstrip(".!?")
    scene = ROLE_SCENE.get(role, "a mythic scene")
    return f"{STYLE_PREFIX}{scene}, {clause[:1].lower() + clause[1:] if clause else ''}.".replace(", .", ".")


def est_seconds(text: str) -> float:
    return round(len(text.split()) / SPEECH_WPS, 2)


def _merge_to_max(items: list) -> list:
    """Merge the shortest adjacent pair (same-role preferred) until <= MAX."""
    items = [dict(i) for i in items]
    while len(items) > MAX_BEATS:
        best, best_len = 0, None
        for i in range(len(items) - 1):
            n = len(items[i]["narration"]) + len(items[i + 1]["narration"])
            if items[i]["role"] != items[i + 1]["role"]:
                n += 1000  # prefer merging inside one role
            if best_len is None or n < best_len:
                best, best_len = i, n
        a, b = items[best], items.pop(best + 1)
        a["narration"] = a["narration"].rstrip() + " " + b["narration"].lstrip()
        a["visual"] = make_visual(a["role"], split_sentences(a["narration"])[0])
    return items


def _norm(text: str) -> str:
    return re.sub(r"\W+", "", text).lower()


def _assist(items: list, cfg: Config) -> list:
    import json

    messages = [
        {"role": "system", "content": STORYBOARD_ASSIST_SYSTEM},
        {"role": "user", "content": json.dumps(items, ensure_ascii=False)},
    ]
    try:
        data = chat_json(messages, cfg, '{"beats": [{"role": str, "narration": str, "visual": str}]}')
    except StageError as exc:
        if exc.stage == "config":
            raise
        raise StageError("storyboard", exc.message)
    raw = data.get("beats") if isinstance(data, dict) else data
    if not isinstance(raw, list):
        raise StageError("storyboard", "assist LLM returned no beats list")
    out = []
    for b in raw:
        if not isinstance(b, dict) or not str(b.get("narration", "")).strip():
            raise StageError("storyboard", "assist LLM returned an invalid beat")
        role = b.get("role") or "hook"
        visual = str(b.get("visual") or "").strip() or make_visual(role, b["narration"])
        if not visual.lower().startswith("watercolor"):
            visual = STYLE_PREFIX + visual
        out.append({"role": role, "narration": b["narration"].strip(), "visual": visual})
    if _norm("".join(o["narration"] for o in out)) != _norm("".join(i["narration"] for i in items)):
        raise StageError("storyboard", "assist LLM changed the narration text; refusing to voice it")
    return out


def run(run_dir: Path, cfg: Config) -> dict:
    run_dir = Path(run_dir)
    try:
        script = read_json(run_dir / "script.json")
    except (OSError, ValueError) as exc:
        raise StageError("storyboard", f"cannot read script.json: {exc}")
    items = []
    for beat in script.get("beats", []):
        for sentence in split_sentences(beat["text"]):
            items.append(
                {"role": beat["role"], "narration": sentence, "visual": make_visual(beat["role"], sentence)}
            )
    if len(items) > MAX_BEATS:
        items = _merge_to_max(items)
    elif len(items) < MIN_BEATS:
        items = _assist(items, cfg)
        if len(items) > MAX_BEATS:
            items = _merge_to_max(items)
        if len(items) < MIN_BEATS:
            raise StageError("storyboard", f"only {len(items)} beats after assist, need {MIN_BEATS}+")
    beats = [
        {
            "index": i,
            "role": it["role"],
            "narration": it["narration"],
            "visual": it["visual"],
            "est_seconds": est_seconds(it["narration"]),
        }
        for i, it in enumerate(items, start=1)
    ]
    write_json(run_dir / "storyboard.json", beats)
    return {"beats": beats}


if __name__ == "__main__":
    from .util import stage_cli

    stage_cli("storyboard", run, "Re-run stage 2 from script.json")
