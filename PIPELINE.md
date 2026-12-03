# MythForge: Pipeline Walkthrough

End-to-end flow for one run. Every stage reads and writes files in
`output/<run_id>/`; nothing is hidden in memory between stages.

## Stage 0: Run setup (`src/pipeline.py`)

- Input: `--theme "<string>"` (Chinese or English). An empty theme exits 2
  before any external call. A missing LLM setting in `.env` fails before a
  run folder is created.
- Creates `run_id` = `YYYYMMDD-HHMMSS-<slug>` (Chinese themes slugify
  to `myth-<hash6>`), makes the run folder, writes `status.json` after every stage (status,
  per-stage timings, warnings, error). Exit codes: 0 / 2 usage / 3 stage
  failure. `--run-dir` with `--from-stage` resumes an existing folder.

## Stage 1: Script (`src/script_stage.py`)

- Calls the configured free LLM once via `src/llm_client.py`
  (OpenAI-compatible chat completions; OpenRouter / NIM / Groq).
- Prompt (`src/prompts.py`) demands JSON only: title, modern-anchor
  hook, 8 ordered beat roles (hook → want → obstacle → escalation →
  twist → near-success-failure → choice-with-cost → concrete ending),
  closing question. 150–200 English words.
- Outputs: `input.json`, `script.json`, `script.txt`.
- Role order and presence are validated; word count outside 120-240
  only adds a warning to `status.json`.
- Failure: invalid JSON → one repair call → `StageError("script")`.

## Stage 2: Storyboard (`src/storyboard_stage.py`)

- Splits the script's narration into sentences → 12–16 beats.
  Under 12 → one assist LLM call; over 16 → merge shortest neighbours.
- Each beat gets a one-sentence watercolor-style `visual` description
  and an estimated duration (words ÷ 2.5).
- Output: `storyboard.json`, a list of beats with `index`, `role`,
  `narration`, `visual`, `est_seconds` (and `seconds` after stage 3).

## Stage 3: Narration (`src/tts_stage.py`)

- Synthesizes each beat separately with the local TTS binary
  (Aria voice) → `audio/beat_01.wav` …
- Measures every file's true duration with `ffprobe` and writes the
  real `seconds` back into `storyboard.json` - this is what makes the
  subtitles frame-accurate.
- The CLI shape of the TTS binary is isolated in `synthesize()`: it tries
  `--text/--out`, then positional, then `-o`, and caches the working form
  in `<OUTPUT_ROOT>/.tts_form`.
- Failure: one retry per beat, then the run aborts before rendering.

## Stage 4: Subtitles (`src/subtitle_stage.py`)

- Cumulative beat durations become SRT cue timings; text chunked to
  ≤2 lines × ~28 chars.
- Hand-rolled SRT→ASS conversion with PlayResX 1080 / PlayResY 1920.
  (Burning an SRT directly renders ~6× oversized text - learned in
  production; the ASS step is mandatory.)
- Outputs: `subtitles.srt`, `subtitles.ass`.

## Stage 5: Render (`src/render_stage.py`)

- One static frame per beat (from `assets/`, or ffmpeg-generated
  placeholder frames), held for exactly that beat's audio duration.
- Concatenates segments + narration, burns the ASS subtitles with the
  `ass` filter, encodes 1080×1920 / 30 fps / libx264 / AAC /
  `+faststart`.
- Verifies the result with `ffprobe` (resolution, duration ±2 s) and
  records it in `status.json`.
- Intermediates: `frames/`, `segments/`, `narration.wav`.
- Output: `final.mp4`.

## Stage 6: Publish pack (`src/publish_stage.py`)

- Pure templating, no LLM call: title (hook first, ≤80 chars),
  caption ending with the closing question, 5 hashtags, and the book
  line for "Chinese Myths & Legends" by Julian Vance.
- Output: `publish_pack.md`.

## Re-running one stage

Every stage module is executable on its own:

```bash
python -m src.tts_stage --run-dir output/<run_id>
python -m src.render_stage --run-dir output/<run_id>
```

Shared helpers (JSON IO, `status.json` merge, ffprobe, the stage CLI)
live in `src/util.py`.

This is the Frankenstein advantage: swap a body part (a different TTS
voice, new frames, a re-cut render) without re-growing the whole
creature - and without burning more LLM calls.
