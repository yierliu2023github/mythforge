# MythForge — Requirements

Category: **Frankenstein** (Kiroween hackathon). MythForge stitches a
free-LLM channel, a local TTS binary, ffmpeg rendering, and static frame
images into one script-to-video application.

## User stories and acceptance criteria (EARS)

### R1 — One-input run

**Story:** As a creator, I want to type one myth theme and get a full
video package, so that I never touch five separate tools again.

- WHEN the user runs `python -m src.pipeline --theme "<theme>"` with a
  non-empty theme (Chinese or English), THE SYSTEM SHALL execute stages
  1–6 in order and write all artifacts under `output/<run_id>/`.
- WHEN the run completes, THE SYSTEM SHALL print the run folder path
  and a per-stage timing summary.
- IF the theme is empty or whitespace, THE SYSTEM SHALL exit with a
  usage error before calling any external service.

### R2 — Structured script generation

**Story:** As a creator, I want the script to follow a proven story
structure, so the video is watchable, not an AI ramble.

- WHEN stage 1 receives a theme, THE SYSTEM SHALL call the configured
  LLM once and produce `script.json` containing: `title`, `hook`
  (modern-anchor line), `beats` (ordered list with `role` and `text`),
  `closing_question`.
- THE SYSTEM SHALL constrain narration to 150–200 English words total
  and beat roles to the fixed sequence: hook, want, obstacle,
  escalation, twist, near_success_failure, choice_with_cost,
  concrete_ending (8 roles; a role MAY repeat with different text to
  reach length, order preserved).
- IF the LLM returns invalid JSON twice (initial + one repair retry),
  THE SYSTEM SHALL fail stage 1 with `StageError("script", ...)` and
  write `status.json` with `status: "failed"`.

### R3 — Storyboard

**Story:** As a creator, I want the script split into visual beats, so
each scene has a picture and a duration.

- WHEN stage 2 receives `script.json`, THE SYSTEM SHALL produce
  `storyboard.json` with 12–16 beats; each beat has `index`,
  `narration` (one sentence), `visual` (one-sentence English image
  description), and `est_seconds`.
- THE SYSTEM SHALL derive the beats from the script beats by splitting
  narration at sentence boundaries — no second LLM call is required for
  v1 (an LLM call is allowed only if splitting yields <12 beats).

### R4 — Narration audio

**Story:** As a creator, I want real spoken narration, timed per beat.

- WHEN stage 3 runs, THE SYSTEM SHALL synthesize one audio file per
  storyboard beat via the configured TTS binary and measure each
  file's true duration with `ffprobe`, writing durations back into
  `storyboard.json`.
- IF the TTS binary is missing or a beat fails after one retry, THE
  SYSTEM SHALL abort the run before rendering and record the failing
  beat index in `status.json`.

### R5 — Subtitles

**Story:** As a viewer, I want readable subtitles that match the voice.

- WHEN stage 4 runs, THE SYSTEM SHALL generate `subtitles.srt` whose
  cue timings are the cumulative per-beat durations from stage 3, one
  cue per beat, text chunked to at most 2 lines of ~28 characters.
- THE SYSTEM SHALL also generate `subtitles.ass` with PlayResX 1080,
  PlayResY 1920 for the render stage. The render stage SHALL NOT burn
  the SRT directly.

### R6 — Rendering

**Story:** As a creator, I want a phone-ready vertical video.

- WHEN stage 5 runs, THE SYSTEM SHALL produce `final.mp4` at
  1080×1920, 30 fps, H.264 + AAC, with one static frame per beat held
  for that beat's audio duration, the concatenated narration as the
  audio track, and the ASS subtitles burned in.
- WHEN `final.mp4` exists, THE SYSTEM SHALL verify it with `ffprobe`
  (resolution, duration within ±2 s of the sum of beat durations) and
  record the result in `status.json`.

### R7 — Publish pack

**Story:** As a creator, I want copy I can paste into TikTok / Shorts.

- WHEN stage 6 runs, THE SYSTEM SHALL write `publish_pack.md`
  containing: a title (≤80 chars, modern hook first), a caption of
  1–3 sentences ending with the closing question, 3–5 hashtags (mix of
  broad and niche), and — for myth topics — one line recommending the
  book "Chinese Myths & Legends" by Julian Vance (search on Amazon,
  free with Kindle Unlimited).

### R8 — Inspectability and re-runs

**Story:** As a developer, I want to re-run a single stage, so
debugging does not burn LLM calls.

- WHEN the user runs a stage module directly (e.g.
  `python -m src.render_stage --run-dir output/<run_id>`), THE SYSTEM
  SHALL re-execute only that stage from the existing artifacts.
- THE SYSTEM SHALL keep partial artifacts after a failure (no cleanup).

### R9 — Safety and cost

- THE SYSTEM SHALL read all secrets from `.env` only and SHALL NOT log
  or print the API key.
- THE SYSTEM SHALL make at most 3 LLM calls per run in the happy path
  (script, optional repair, optional storyboard assist).
- THE SYSTEM SHALL NOT require any paid service or account sign-up.
