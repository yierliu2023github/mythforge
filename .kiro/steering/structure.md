---
inclusion: always
---

# MythForge — Structure Steering

## Repository layout

```text
mythforge/
├── .kiro/
│   ├── steering/            # product.md, tech.md, structure.md
│   └── specs/mythforge/     # requirements.md, design.md, tasks.md
├── src/
│   ├── __init__.py
│   ├── config.py            # .env loading, single config entry point
│   ├── llm_client.py        # OpenAI-compatible chat client (all providers)
│   ├── prompts.py           # script + storyboard prompt templates
│   ├── script_stage.py      # stage 1: theme -> script.json / script.txt
│   ├── storyboard_stage.py  # stage 2: script -> storyboard.json
│   ├── tts_stage.py         # stage 3: beats -> per-beat audio + durations
│   ├── subtitle_stage.py    # stage 4: durations -> subtitles.srt / .ass
│   ├── render_stage.py      # stage 5: frames + audio + subs -> final.mp4
│   ├── publish_stage.py     # stage 6: script + theme -> publish_pack.md
│   └── pipeline.py          # CLI orchestrator: runs stages 1-6 in order
├── assets/
│   └── .gitkeep             # static frame images live here (optional)
├── examples/
│   └── theme-yugong.json    # example input
├── output/
│   └── .gitkeep             # run artifacts (gitignored except .gitkeep)
├── .env.example
├── .gitignore
├── PIPELINE.md
├── DEMO-SCRIPT.md
└── README.md
```

## Run artifact layout (one folder per run)

```text
output/<run_id>/                 # run_id = YYYYMMDD-HHMMSS-<slug>
├── input.json                   # the theme + options the run started with
├── script.json                  # structured script (beats with roles)
├── script.txt                   # plain narration text
├── storyboard.json              # 12-16 beats: index, narration, visual, seconds
├── audio/beat_01.wav ...        # per-beat TTS audio
├── subtitles.srt
├── subtitles.ass
├── final.mp4                    # 1080x1920, burned-in subtitles
├── publish_pack.md              # title, caption, hashtags, closing question
└── status.json                  # status, per-stage timing, error if any
```

## Conventions

- One stage = one module = one `run(...)` function with typed inputs
  and outputs (paths and dicts, no globals).
- Stages communicate ONLY through files in the run folder plus the
  values returned by `run(...)`. No stage reaches into another stage's
  internals.
- All file paths are built with `pathlib.Path`. No hardcoded absolute
  paths except the TTS binary default, which lives in `config.py`.
- JSON artifacts are written with `ensure_ascii=False, indent=2`
  (Chinese theme text must stay readable).
- Slugs: lowercase ASCII, non-alphanumerics collapsed to `-`, max 40
  chars. Chinese themes slugify to `myth-<hash6>` using a short SHA-1
  of the theme string.
- No generated media (mp4/wav) is ever committed; `output/` and
  `assets/` media are gitignored.
