---
inclusion: always
---

# MythForge — Product Steering

## What MythForge is

MythForge is a one-input video forge for short myth storytelling videos.
The user types ONE myth theme (Chinese or English, e.g. "月老红线" or
"Yu Gong moves the mountain"), and MythForge produces a complete,
publish-ready vertical short video package:

1. A structured English narration script (150–200 words)
2. A 12–16 beat storyboard (one visual description per beat)
3. Synthesized English TTS narration audio
4. SRT subtitles timed to the narration
5. A rendered vertical MP4 (1080×1920) with burned-in subtitles
6. A publish pack: title, caption, hashtags

## Hackathon category: Frankenstein

MythForge is a Frankenstein project: it stitches together several
pre-existing, heterogeneous systems that were never designed to work
together into one new application:

- Free LLM channels (OpenRouter / NVIDIA NIM / Groq) — script + storyboard
- A local TTS binary (`/opt/hatch/bin/tts`, Aria voice) — narration
- ffmpeg — subtitle burn-in and vertical video composition
- Static watercolor-style frame images (placeholder / text frames are
  acceptable for v1) — visuals
- An AutoClip-style staged pipeline (script → beats → audio → subs → render)

The stitching IS the product. Each stage must be independently runnable,
inspectable, and re-runnable without redoing the earlier stages.

## Target users

- Solo short-video creators making myth / story content for TikTok,
  YouTube Shorts, Facebook Reels
- Children's-content creators who need a full script-to-video draft in
  minutes instead of hours

## Product rules (non-negotiable)

- ONE input: a theme string. No other required input for the happy path.
- All narration and on-screen text is in ENGLISH, even when the theme is
  given in Chinese.
- Every run writes ALL stage artifacts to disk under `output/<run_id>/`
  (script, storyboard, audio, subtitles, video, publish pack) so any
  stage can be inspected or re-run.
- The pipeline must degrade gracefully: if the LLM channel fails, fail
  loudly with the stage name; if TTS fails, stop before rendering; never
  silently produce a video with missing narration.
- Total runtime target on an ordinary laptop: under 5 minutes per theme.
- No paid APIs, no API keys committed to the repo, no account sign-ups.

## Script quality bar (this is our production standard, v3)

Every generated script MUST follow this exact beat structure:

1. Cold-open hook (first 2 seconds: a modern-life anchor line — why a
   modern viewer should care)
2. Want — the protagonist wants something specific
3. Obstacle
4. Escalation
5. Twist (at least one genuine reversal)
6. Near-success, then failure
7. Choice with a cost
8. Concrete-detail ending (a specific object / sound / image — NEVER a
   moral-summary ending)
9. Closing question to the viewer (in the caption, and optionally as
   the last narration line)

Length: 150–200 English words of narration (≈ 55–70 seconds spoken).

## Out of scope for v1

- Uploading / publishing to any platform (output is a local package only)
- AI image generation (static frames / placeholders are fine)
- Music generation (an optional silent or fixed music bed is fine)
- A GUI (CLI first; a thin local web UI is a stretch goal only)
- Non-myth topics (the prompt templates are myth-tuned)
