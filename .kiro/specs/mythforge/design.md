# MythForge — Design

## Architecture

A linear staged pipeline. Each stage is a pure-ish function over files
in a run folder; the orchestrator sequences them and records status.

```text
 theme (str)
    │
    ▼
 [1 script_stage]      ── LLM call ──► script.json, script.txt
    │
    ▼
 [2 storyboard_stage]  ── split ─────► storyboard.json (12–16 beats)
    │
    ▼
 [3 tts_stage]         ── TTS bin ───► audio/beat_NN.wav + durations
    │
    ▼
 [4 subtitle_stage]    ── timing ────► subtitles.srt, subtitles.ass
    │
    ▼
 [5 render_stage]      ── ffmpeg ────► final.mp4 (+ ffprobe verify)
    │
    ▼
 [6 publish_stage]     ── template ──► publish_pack.md
```

## Modules and interfaces

All stage functions share the signature shape:

```python
def run(run_dir: Path, cfg: Config, ...) -> dict: ...
```

`Config` (from `src/config.py`) is a frozen dataclass:
`llm_base_url, llm_api_key, llm_model, tts_bin, output_root,
assets_dir`.

### config.py

- `load_config(env_path: Path = Path(".env")) -> Config`
- Hand-rolled `.env` parser: `KEY=VALUE` lines, `#` comments, optional
  quotes. Missing optional keys fall back to defaults
  (`TTS_BIN=/opt/hatch/bin/tts`, `OUTPUT_ROOT=output`).
- Missing `LLM_API_KEY` raises `StageError("config", ...)` only when an
  LLM stage is about to run (standalone render re-runs must work
  without a key).

### llm_client.py

- `chat(messages: list[dict], cfg: Config, *, json_mode: bool = True)
  -> str` — POSTs to `{llm_base_url}/chat/completions` with `requests`,
  120 s timeout, 2 retries with 5 s backoff.
- `chat_json(messages, cfg) -> dict` — calls `chat`, strips code
  fences, `json.loads`; on failure sends ONE repair message ("Return
  only valid JSON matching this schema: ...") and parses again; raises
  `StageError("llm", ...)` after that.

### prompts.py

- `SCRIPT_SYSTEM` — instructs: English only; 150–200 words; the 8 fixed
  beat roles in order; concrete-detail ending; no moral summary; JSON
  output with keys `title, hook, beats[{role, text}], closing_question`.
- `SCRIPT_USER(theme)` — theme inserted verbatim (Chinese or English).
- `STORYBOARD_ASSIST_SYSTEM` — only used if sentence-splitting yields
  fewer than 12 beats: expand beats to 12–16, one `visual` sentence
  each, JSON list output.

### script_stage.py

- `run(run_dir, cfg, theme) -> dict`
- Writes `input.json` (`{theme, started_at}`), calls `chat_json`,
  validates word count 120–240 (soft bounds around the 150–200 target;
  warn in status, do not fail), validates role order, writes
  `script.json` + `script.txt` (narration lines joined by spaces).

### storyboard_stage.py

- `run(run_dir, cfg) -> dict`
- Loads `script.json`; splits each beat's text into sentences
  (regex on `. ! ?` keeping punctuation). Each sentence becomes one
  storyboard beat with `visual` derived from a template:
  `"Watercolor storybook illustration: <sentence keywords scene>"` —
  v1 visual text is a prompt-style description built from the beat's
  role + a scene phrase extracted from the sentence (first clause).
  If total beats < 12, call `chat_json` with the assist prompt; if
  > 16, merge shortest adjacent pairs.
- `est_seconds` = words / 2.5 (rough speech rate), refined in stage 3.

### tts_stage.py

- `synthesize(text: str, out_path: Path, cfg: Config) -> None` — the
  ONLY place that knows the TTS binary's CLI. Discovers usage by
  trying, in order: `tts --text <text> --out <path>`,
  `tts <text> <path>`, `tts -o <path> <text>`; caches the working form
  in `output/.tts_form` for later runs.
- `run(run_dir, cfg) -> dict` — for each storyboard beat: synthesize
  `audio/beat_NN.wav`, probe duration with
  `ffprobe -show_entries format=duration`, round to 2 decimals, write
  `seconds` back into `storyboard.json`. One retry per beat, then
  `StageError("tts", beat index)`.

### subtitle_stage.py

- `run(run_dir, cfg) -> dict`
- Cumulative timing from storyboard `seconds`. Chunk each beat's text
  to ≤2 lines × ~28 chars (word wrap, no mid-word breaks).
- Writes SRT (standard `HH:MM:SS,mmm` format).
- Converts to ASS with PlayResX 1080 / PlayResY 1920, a single Default
  style (bold white, black outline, bottom-center, font size scaled to
  the 1920-tall canvas). Hand-rolled SRT→ASS conversion in this module
  (no external converter).

### render_stage.py

- `run(run_dir, cfg) -> dict`
- Frame per beat: if `assets/` contains images, cycle them; otherwise
  generate a placeholder frame per beat with ffmpeg:
  `color=c=0x2b4a67:s=1080x1920` + `drawtext` of the beat number and a
  short visual phrase, OR a pre-rendered PNG via PIL-free pure ffmpeg.
  Frames are PNGs in `run_dir/frames/`.
- Build video: per-beat segment = looped frame for `seconds` + beat
  audio; concat segments; burn ASS with the `ass` filter in the same
  or a second pass. Encode libx264, preset medium, crf 20, AAC 128k,
  `+faststart`.
- Verify with `ffprobe`: width 1080, height 1920, duration within
  ±2 s of total beat seconds; write results into `status.json`.

### publish_stage.py

- `run(run_dir, cfg) -> dict` — pure templating, no LLM call.
- Title: `<modern hook> — <title>` trimmed to 80 chars.
- Caption: hook + one summary sentence + closing question.
- Hashtags: fixed pool by topic type (`#chinesemythology #mythology
  #bedtimestories #storytime #folktale`), pick 5.
- Book line for myth topics (always on for v1).

### pipeline.py

- CLI: `python -m src.pipeline --theme "..." [--run-dir <existing>]`
- Creates `run_id` (`YYYYMMDD-HHMMSS-<slug>`), the run folder, runs
  stages 1–6 (or from an existing folder for stage re-runs via each
  module's own `__main__`), times each stage, maintains `status.json`
  after every stage, prints the stage log lines and final summary.
- Exit codes: 0 success, 2 usage error, 3 stage failure.

## Data flow notes

- The run folder is the single source of truth. `storyboard.json` is
  mutated exactly once after creation (stage 3 adds real `seconds`).
- Nothing is streamed between stages in memory except return dicts
  used for status/timing.

## Failure modes

| Failure              | Handling                                             |
|----------------------|------------------------------------------------------|
| LLM timeout / 5xx    | retry ×2, then StageError("script")                  |
| LLM invalid JSON     | one repair call, then fail                           |
| TTS binary missing   | fail at stage 3 before any rendering                 |
| One beat TTS fails   | retry once, then abort run, record beat index        |
| ffmpeg missing       | fail fast in stage 5 (and stage 3 probing)           |
| Render verify fails  | status.json records mismatch; exit code 3            |
