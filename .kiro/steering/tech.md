---
inclusion: always
---

# MythForge — Tech Steering

## Stack

- Language: Python 3.10+ (type hints encouraged, not enforced)
- Dependencies: Python standard library + `requests` ONLY.
  No other third-party packages. No virtualenv gymnastics: the app must
  run with a system Python that has `requests` installed.
- External binaries (called via `subprocess`, never linked):
  - `ffmpeg` and `ffprobe` on PATH — rendering, subtitle burn-in, probing
  - `/opt/hatch/bin/tts` — TTS narration (see TTS contract below). The
    path is configurable via `TTS_BIN` in `.env`; if the binary is
    missing, the pipeline stops at the audio stage with a clear error.

## LLM access (free channels only)

All LLM calls go through ONE module (`src/llm_client.py`) speaking the
OpenAI-compatible chat-completions shape. Provider is chosen by `.env`:

| Provider      | Base URL env var        | Model env var   | Notes                    |
|---------------|-------------------------|-----------------|--------------------------|
| OpenRouter    | `LLM_BASE_URL`          | `LLM_MODEL`     | Primary channel          |
| NVIDIA NIM    | `LLM_BASE_URL`          | `LLM_MODEL`     | Backup, Nemotron models  |
| Groq          | `LLM_BASE_URL`          | `LLM_MODEL`     | Backup, fast inference   |

- Auth: `Authorization: Bearer <LLM_API_KEY>` from `.env` only.
- Timeout: 120 s per call. Retry: 2 attempts with 5 s backoff.
- Response handling: the script and storyboard prompts demand JSON-only
  output. Parse defensively (strip code fences); on parse failure,
  retry once with a repair prompt, then fail the stage loudly.
- NEVER hardcode a key, a model name, or a base URL in source code.

## TTS contract

- Invocation: `"$TTS_BIN" <text_file_or_flag>` — the exact CLI shape of
  `/opt/hatch/bin/tts` is discovered at runtime setup; wrap it in
  `src/tts_stage.py` behind ONE function `synthesize(text, out_path)`.
- Voice: Aria (`avocado_v2:MAI_01`) where the binary supports voice
  selection; otherwise the binary default.
- Input: the narration text of ONE beat at a time (per-beat synthesis
  makes re-runs cheap and subtitle timing measurable).
- Output: one audio file per beat (`beat_01.wav` …) plus measured
  per-beat durations (via `ffprobe`) used to build the SRT timeline.
- Fallback: if TTS fails for a beat, retry once; if it still fails,
  abort the run before rendering. No silent placeholder audio.

## ffmpeg rendering contract

- Canvas: 1080×1920, 30 fps, H.264 (`libx264`), AAC audio, `yuv420p`,
  `+faststart`.
- Frames: one static image per beat, held for that beat's audio
  duration. v1 frames may be generated placeholder frames (solid
  watercolor-toned background + beat text) produced by ffmpeg itself
  (`color` source + `drawtext`) or copied from `assets/`.
- Subtitles: SRT generated from per-beat durations, converted to ASS
  before burning. NEVER burn an SRT directly with the `subtitles`
  filter (it renders oversized). The ASS must set PlayResX 1080 /
  PlayResY 1920 and short chunked lines. Use the `ass` filter.
- Concat: build the video with the ffmpeg concat demuxer or a filter
  graph; audio is the concatenated per-beat narration files.

## Configuration

- All configuration via `.env` in the repo root (see `.env.example`).
  Load it with a tiny hand-rolled parser in `src/config.py` (no
  python-dotenv dependency).
- Every stage reads config through `config.py` only.

## Error handling & logging

- Each stage raises `StageError(stage_name, message)` on failure.
- The CLI prints one line per stage: `[stage] ok (Xs)` or
  `[stage] FAILED: message`, and a final summary with the run folder.
- A run that fails midway leaves its partial artifacts in place and
  writes `output/<run_id>/status.json` with `status: "failed"` and the
  failing stage. Successful runs write `status: "done"`.

## Testing / verification

- `python -m src.pipeline --theme "Yu Gong moves the mountain"` must
  complete end-to-end on a machine with ffmpeg and the TTS binary.
- Each stage module exposes a `run(...)` function that can be invoked
  standalone for debugging (guarded by `if __name__ == "__main__":`).
