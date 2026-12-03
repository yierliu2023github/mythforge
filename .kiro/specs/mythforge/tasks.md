# MythForge — Implementation Tasks

Execute top to bottom. Each task is independently checkable. Do not
skip the verification step of a task before moving on.

## 0. Project scaffolding

- [x] 0.1 Create the directory layout from `.kiro/steering/structure.md`
      (`src/`, `assets/`, `examples/`, `output/` with `.gitkeep` files)
- [x] 0.2 Write `.gitignore` (`.env`, `output/*` except `.gitkeep`,
      `__pycache__/`, `*.wav`, `*.mp4`, `.tts_form`)
- [x] 0.3 Write `.env.example` with variable NAMES only:
      `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `TTS_BIN`,
      `OUTPUT_ROOT`
- [x] 0.4 Add empty `src/__init__.py`
- [x] 0.5 Verify: `python -c "import src"` exits 0

## 1. Config

- [x] 1.1 Implement `src/config.py`: hand-rolled `.env` parser +
      frozen `Config` dataclass + `load_config()` per design.md
- [x] 1.2 Implement `StageError` in `src/config.py` (or `src/errors.py`)
      with `stage` and `message` attributes
- [x] 1.3 Verify: with a dummy `.env`, `load_config()` returns defaults
      for missing optional keys and never prints the API key

## 2. LLM client

- [x] 2.1 Implement `src/llm_client.py::chat()` — POST
      `{base}/chat/completions` via `requests`, Bearer auth, 120 s
      timeout, 2 retries / 5 s backoff
- [x] 2.2 Implement `chat_json()` — fence stripping, `json.loads`,
      one repair retry, then `StageError("llm", ...)`
- [ ] 2.3 Verify: against the configured free channel, `chat_json`
      returns a dict for the prompt "Return JSON: {\"ok\": true}"

## 3. Prompts + script stage

- [x] 3.1 Write `src/prompts.py` with `SCRIPT_SYSTEM`,
      `SCRIPT_USER(theme)`, `STORYBOARD_ASSIST_SYSTEM` per design.md
      (8 fixed beat roles, 150–200 words, concrete-detail ending,
      no moral summary, JSON schema spelled out)
- [x] 3.2 Implement `src/script_stage.py::run()` — writes `input.json`,
      `script.json`, `script.txt`; validates role order; soft-checks
      word count (warn at <120 or >240, do not fail)
- [ ] 3.3 Verify: run stage 1 standalone for theme
      "Yu Gong moves the mountain"; inspect `script.json` by eye —
      hook is a modern-anchor line, last beat is a concrete detail

## 4. Storyboard stage

- [x] 4.1 Implement sentence splitting + beat building in
      `src/storyboard_stage.py::run()` (12–16 beats, merge-if-over,
      assist-LLM-call-if-under)
- [x] 4.2 Implement `visual` text generation (role + first-clause
      scene phrase, watercolor storybook style prefix)
- [ ] 4.3 Verify: storyboard for the Yu Gong run has 12–16 beats,
      each with `narration`, `visual`, `est_seconds`

## 5. TTS stage

- [x] 5.1 Implement `src/tts_stage.py::synthesize()` with the CLI-form
      discovery order from design.md and the `output/.tts_form` cache
- [x] 5.2 Implement `run()` — per-beat synthesis to
      `audio/beat_NN.wav`, `ffprobe` duration measurement, write
      `seconds` back into `storyboard.json`, one retry per beat
- [ ] 5.3 Verify: all beats of the Yu Gong run have audio files and
      `seconds > 0`; total duration is 40–90 s

## 6. Subtitle stage

- [x] 6.1 Implement SRT writing (cumulative timings, ≤2 lines ×
      ~28 chars per cue) in `src/subtitle_stage.py`
- [x] 6.2 Implement hand-rolled SRT→ASS conversion (PlayResX 1080,
      PlayResY 1920, bold white with black outline, bottom-center)
- [ ] 6.3 Verify: open `subtitles.srt` — cue times are contiguous and
      cover the full audio duration; ASS header shows PlayRes 1080×1920

## 7. Render stage

- [x] 7.1 Implement placeholder frame generation (ffmpeg `color` +
      `drawtext`) and `assets/` image cycling in `src/render_stage.py`
- [x] 7.2 Implement per-beat segment build + concat + narration audio
      assembly
- [x] 7.3 Implement ASS burn-in via the `ass` filter (NEVER the
      `subtitles` filter on the SRT) and final encode
      (1080×1920, 30 fps, libx264 crf 20, AAC 128k, +faststart)
- [x] 7.4 Implement `ffprobe` verification (resolution + duration
      ±2 s) written into `status.json`
- [ ] 7.5 Verify: play `final.mp4` — subtitles are readable and
      correctly sized, narration is audible, no silent beats

## 8. Publish stage

- [x] 8.1 Implement `src/publish_stage.py::run()` — title (≤80 chars,
      hook first), caption ending with the closing question, 5
      hashtags, the Julian Vance book line
- [ ] 8.2 Verify: `publish_pack.md` reads as paste-ready copy

## 9. Pipeline orchestrator

- [x] 9.1 Implement `src/pipeline.py` CLI (`--theme`, slug + run_id
      generation incl. Chinese-theme `myth-<hash6>` rule, stage
      sequencing, per-stage timing, `status.json` maintenance, exit
      codes 0/2/3)
- [x] 9.2 Add `if __name__ == "__main__":` standalone re-run entry
      points (`--run-dir`) to stages 2–6
- [ ] 9.3 Verify: full clean run from scratch on theme
      "月老红线" (Chinese input) completes with `status: "done"` and
      all artifacts present

## 10. Docs and demo readiness

- [x] 10.1 Finalize `README.md` (what it is, Frankenstein stitching
      list, setup, usage, output layout)
- [x] 10.2 Finalize `PIPELINE.md` walkthrough against the real code
- [ ] 10.3 Do one timed end-to-end run and record the wall-clock time
      in README (target < 5 min)
- [ ] 10.4 Record the demo video following `DEMO-SCRIPT.md`
      (≤ 3 minutes), upload unlisted/public to YouTube
- [ ] 10.5 Confirm the GitHub repo is public and contains `/.kiro`
