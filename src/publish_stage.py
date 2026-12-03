"""Stage 6: script.json -> publish_pack.md (pure templating, no LLM)."""
from __future__ import annotations

from pathlib import Path

from .config import Config, StageError
from .storyboard_stage import split_sentences
from .util import read_json

TITLE_MAX = 80
HASHTAGS = ["#chinesemythology", "#mythology", "#bedtimestories", "#storytime", "#folktale"]
BOOK_LINE = (
    'Want more? Read "Chinese Myths & Legends" by Julian Vance '
    "(search on Amazon, free with Kindle Unlimited)."
)


def trim(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[: limit - 3].rsplit(" ", 1)[0].rstrip(",;:.")
    return cut + "..."


def make_title(hook: str, title: str) -> str:
    hook, title = hook.strip(), title.strip()
    if not title:
        return trim(hook, TITLE_MAX)
    return trim(f"{hook} | {title}", TITLE_MAX)


def run(run_dir: Path, cfg: Config) -> dict:
    run_dir = Path(run_dir)
    try:
        script = read_json(run_dir / "script.json")
    except (OSError, ValueError) as exc:
        raise StageError("publish", f"cannot read script.json: {exc}")
    beats = script["beats"]
    hook = script.get("hook") or beats[0]["text"]
    question = script["closing_question"].strip()
    summary = next((b["text"] for b in beats if b["role"] == "want"), beats[0]["text"])
    summary = (split_sentences(summary) or [summary])[0]
    caption = " ".join([hook.strip(), summary, question])
    title = make_title(hook, script.get("title", ""))
    md = (
        "# Publish pack\n\n"
        f"## Title\n\n{title}\n\n"
        f"## Caption\n\n{caption}\n\n"
        f"## Hashtags\n\n{' '.join(HASHTAGS)}\n\n"
        f"## Closing question\n\n{question}\n\n"
        f"## Book\n\n{BOOK_LINE}\n"
    )
    (run_dir / "publish_pack.md").write_text(md, encoding="utf-8")
    return {"title": title}


if __name__ == "__main__":
    from .util import stage_cli

    stage_cli("publish", run, "Re-run stage 6 from script.json")
