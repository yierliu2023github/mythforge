# MythForge

**One myth theme in. One publish-ready vertical short video out.**

MythForge is a script-to-video forge for myth storytelling shorts.
Type a theme — `月老红线`, "Yu Gong moves the mountain", "Chang'e
flies to the moon" — and MythForge writes the story, voices it,
subtitles it, renders it, and hands you a finished 1080×1920 MP4 plus
a paste-ready publish pack (title, caption, hashtags).

Built for the **Kiroween hackathon, Frankenstein category**.

## The Frankenstein stitching

MythForge is deliberately stitched together from pre-existing systems
that were never designed to meet:

| Body part | System | Job in MythForge |
|-----------|--------|------------------|
| Brain | Free LLM channels — OpenRouter / NVIDIA NIM / Groq (OpenAI-compatible) | Writes the structured script + storyboard |
| Voice | Local TTS binary (`/opt/hatch/bin/tts`, Aria voice) | Per-beat English narration |
| Hands | ffmpeg + ffprobe | Subtitle burn-in, vertical render, verification |
| Skin | Static watercolor-style frames (placeholders in v1) | One visual per beat |
| Spine | An AutoClip-style staged pipeline | script → beats → audio → subs → render → publish pack |

Every stage writes its artifacts to disk (`output/<run_id>/`), so the
whole creature is inspectable — and any stage can be re-run alone.

## The story standard

Scripts are not free-form AI text. Every script follows a fixed
8-beat structure proven in daily production: modern-anchor hook →
want → obstacle → escalation → twist → near-success-then-failure →
choice with a cost → concrete-detail ending, plus a closing question
in the caption. 150–200 words, ≈ 60 seconds spoken.

## Setup

Requirements: Python 3.10+ with `requests`, `ffmpeg`/`ffprobe` on
PATH, and a TTS binary (default `/opt/hatch/bin/tts`).

```bash
cp .env.example .env   # fill in ONE free LLM channel key
```

## Usage

```bash
python -m src.pipeline --theme "Yu Gong moves the mountain"
python -m src.pipeline --theme "月老红线"
```

Re-run a single stage against an existing run:

```bash
python -m src.render_stage --run-dir output/20261202-101500-yu-gong
```

## Output

```text
output/<run_id>/
├── script.json / script.txt   # structured script
├── storyboard.json            # 12–16 beats with visuals + timings
├── audio/beat_NN.wav          # per-beat narration
├── subtitles.srt / .ass       # timed subtitles
├── final.mp4                  # 1080×1920, subtitles burned in
├── publish_pack.md            # title, caption, hashtags
└── status.json                # per-stage status + timings
```

See `PIPELINE.md` for the full stage-by-stage walkthrough and
`.kiro/` for the steering docs and spec this app was built from.
