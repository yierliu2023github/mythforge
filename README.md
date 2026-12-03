# MythForge

**One myth theme in. One publish-ready vertical short video out.**

MythForge is a script-to-video forge for myth storytelling shorts.
Type a theme (`月老红线`, "Yu Gong moves the mountain", "Chang'e
flies to the moon") and MythForge writes the story, voices it,
subtitles it, renders it, and hands you a finished 1080×1920 MP4 plus
a paste-ready publish pack (title, caption, hashtags).

Built for the **Kiroween hackathon, Frankenstein category**.

## The Frankenstein stitching

MythForge is deliberately stitched together from pre-existing systems
that were never designed to meet:

| Body part | System | Job in MythForge |
|-----------|--------|------------------|
| Brain | Free LLM channels: OpenRouter / NVIDIA NIM / Groq (OpenAI-compatible) | Writes the structured script + storyboard |
| Voice | Local TTS binary (`/opt/hatch/bin/tts`, Aria voice) | Per-beat English narration |
| Hands | ffmpeg + ffprobe | Subtitle burn-in, vertical render, verification |
| Skin | Per-beat watercolor frames, generated under one locked style anchor | One illustration per beat (warm gold / indigo / rice-paper palette) |
| Ears | Synthesized ambient music bed (numpy sine pad) | Mixed at −24 dB under the narration, faded in/out |
| Spine | An AutoClip-style staged pipeline | script → beats → audio → subs → render → publish pack |

Every stage writes its artifacts to disk (`output/<run_id>/`), so the
whole creature is inspectable, and any stage can be re-run alone.

## The story standard

Scripts are not free-form AI text. Every script follows a fixed
8-beat structure proven in daily production: modern-anchor hook →
want → obstacle → escalation → twist → near-success-then-failure →
choice with a cost → concrete-detail ending, plus a closing question
in the caption. 150–200 words, ≈ 60 seconds spoken.

## Setup

Requirements: Python 3.10+, the `requests` package (the only third-party
dependency), `ffmpeg`/`ffprobe` on PATH, and a TTS binary (default
`/opt/hatch/bin/tts`).

```bash
pip install requests
cp .env.example .env   # then fill in ONE free LLM channel
```

`.env` keys: `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` (required for
stage 1 and the optional storyboard assist call), `TTS_BIN` (default
`/opt/hatch/bin/tts`), `OUTPUT_ROOT` (default `output`). The `.env` file
is gitignored; never commit it.

## Usage

```bash
python -m src.pipeline --theme "Yu Gong moves the mountain"
python -m src.pipeline --theme "月老红线"
```

Flags: `--theme` (required for a new run), `--run-dir <folder>` (reuse an
existing run folder), `--from-stage {script,storyboard,tts,subtitles,render,publish,thumbnail}`
(with `--run-dir`, first stage to execute), `--env <path>`.
Exit codes: 0 success, 2 usage error, 3 stage failure.

Re-run a single stage against an existing run (each stage accepts
`--run-dir` and `--env`):

```bash
python -m src.render_stage --run-dir output/20261202-101500-yu-gong-moves-the-mountain
```

Stage modules: `script_stage`, `storyboard_stage`, `tts_stage`,
`subtitle_stage`, `render_stage`, `publish_stage`, `thumbnail_stage`. Stage 1 re-run needs
`input.json` in the run folder.

Tests (stdlib only, fake LLM/TTS/ffmpeg, no network or keys needed):

```bash
python -m unittest discover -s tests -v
```

## Output

```text
output/<run_id>/
├── input.json                 # theme + start time
├── script.json / script.txt   # structured script
├── storyboard.json            # 12–16 beats with visuals + timings
├── audio/beat_NN.wav          # per-beat narration
├── narration.wav, frames/, segments/  # render intermediates
├── subtitles.srt / .ass       # timed subtitles
├── final.mp4                  # 1080×1920, subtitles burned in
├── publish_pack.md            # title, caption, hashtags
├── thumbnail.png              # cover: hero frame + title (optional stage)
└── status.json                # per-stage status, timings, render verify
```

## Status and timing

The target is under 5 minutes per theme. A timed end-to-end run on real
infrastructure (OpenRouter free channel, `/opt/hatch/bin/tts`, ffmpeg)
was recorded on 2026-12-03: theme "Yu Gong moves the mountain"
completed in **261.9 s** (script 60.7 s, TTS 46.1 s, render 155.0 s,
all other stages < 1 s), producing a 68.1 s vertical video. A second
real run on the Chinese theme "月老红线" completed in 196.6 s.
Per-stage seconds for any run are in `status.json` under `timings`.

**Visual upgrade (2026-12-03):** both runs were re-rendered with per-beat
generated watercolor frames (one locked style anchor: warm gold / indigo /
rice-paper palette, fixed character descriptions per story) replacing the
v1 placeholder frames, plus a synthesized ambient music bed mixed at
−24 dB under the narration. Durations are unchanged (68.1 s / 60.8 s);
`render_verify.music_bed` in each `status.json` records the mix.

**Motion polish (2026-12-03):** the render now gives every beat a slow
smoothstep-eased zoom (alternating in/out, from a 2x upscale) and joins
beats with a uniform 0.4 s crossfade. Segments are rendered one fade
longer than their beat and the crossfades consume exactly that overlap,
so total duration and the subtitle timeline are unchanged (verified:
68.08 s / 60.83 s, `render_verify.motion`). A final, optional
`thumbnail` stage (stage 7) builds `thumbnail.png` — the twist beat's
frame under the story title and the series line; it never blocks a run.

See `PIPELINE.md` for the full stage-by-stage walkthrough and
`.kiro/` for the steering docs and spec this app was built from.
