"""Configuration: hand-rolled .env parser, Config dataclass, StageError."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

DEFAULT_TTS_BIN = "/opt/hatch/bin/tts"
DEFAULT_OUTPUT_ROOT = "output"


class StageError(Exception):
    """Raised by any stage on failure; carries the stage name."""

    def __init__(self, stage: str, message: str):
        super().__init__(f"[{stage}] {message}")
        self.stage = stage
        self.message = message


@dataclass(frozen=True)
class Config:
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    tts_bin: str = DEFAULT_TTS_BIN
    output_root: str = DEFAULT_OUTPUT_ROOT
    assets_dir: str = "assets"

    def __repr__(self) -> str:  # never expose the API key
        return (
            f"Config(llm_base_url={self.llm_base_url!r}, "
            f"llm_api_key={'<set>' if self.llm_api_key else '<unset>'}, "
            f"llm_model={self.llm_model!r}, tts_bin={self.tts_bin!r}, "
            f"output_root={self.output_root!r}, assets_dir={self.assets_dir!r})"
        )

    __str__ = __repr__


def parse_env(text: str) -> dict:
    """Parse KEY=VALUE lines. Supports # comments and optional quotes."""
    values: dict = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            # strip trailing inline comment for unquoted values
            if " #" in value:
                value = value.split(" #", 1)[0].rstrip()
        if key:
            values[key] = value
    return values


def load_config(env_path: Path = Path(".env")) -> Config:
    """Load config from env_path. A missing file yields defaults."""
    env_path = Path(env_path)
    values: dict = {}
    if env_path.is_file():
        values = parse_env(env_path.read_text(encoding="utf-8"))
    return Config(
        llm_base_url=values.get("LLM_BASE_URL", ""),
        llm_api_key=values.get("LLM_API_KEY", ""),
        llm_model=values.get("LLM_MODEL", ""),
        tts_bin=values.get("TTS_BIN") or DEFAULT_TTS_BIN,
        output_root=values.get("OUTPUT_ROOT") or DEFAULT_OUTPUT_ROOT,
    )


def require_llm(cfg: Config) -> None:
    """Raise StageError('config') if LLM settings are missing."""
    missing = [
        name
        for name, val in (
            ("LLM_BASE_URL", cfg.llm_base_url),
            ("LLM_API_KEY", cfg.llm_api_key),
            ("LLM_MODEL", cfg.llm_model),
        )
        if not val
    ]
    if missing:
        raise StageError("config", "missing in .env: " + ", ".join(missing))
