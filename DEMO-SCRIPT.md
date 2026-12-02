# MythForge — Demo Video Script (≤ 3 minutes)

Format: screen recording + English voiceover. Chinese notes in
brackets are production instructions, NOT spoken.
Target length: 2:30–2:50. Record the terminal at a readable font size;
pre-run one theme so a finished `final.mp4` exists as backup.

## Shot list + voiceover

### 0:00–0:20 — The problem
[Screen: a messy desktop / five tool windows — an LLM chat, a TTS
page, a subtitle editor, a video editor, a notes file.]

VO: "Making one sixty-second myth video used to mean five different
tools, a dozen copy-pastes, and half an hour of glue work. The script
lived in one app, the voice in another, the subtitles in a third —
and nothing talked to anything else."

### 0:20–0:35 — The creature
[Screen: MythForge repo on GitHub; highlight the `/.kiro` folder and
the README Frankenstein table.]

VO: "So for Kiroween, I built MythForge — a Frankenstein app. It
stitches a free LLM channel, a local text-to-speech voice, ffmpeg,
and a staged pipeline into one creature with one input: a theme."

### 0:35–0:50 — The spec-driven build (Kiro moment)
[Screen: Kiro open on the project; flip through
`.kiro/specs/mythforge/requirements.md`, `design.md`, `tasks.md`.]

VO: "The whole app was specified before it was coded — requirements,
design, and a task list in the Kiro spec — and Kiro generated the
pipeline stage by stage from those documents."

### 0:50–1:35 — Live run
[Screen: terminal. Type the command with a Chinese theme.]

```bash
python -m src.pipeline --theme "月老红线"
```

[Let the stage lines appear; briefly open `script.json` and
`storyboard.json` in an editor as they land.]

VO: "One theme — the Chinese myth of Yue Lao, the matchmaker god and
his red thread of fate. Watch the stages: the LLM writes a structured
script — hook, want, obstacle, twist, a choice with a cost — never a
generic summary. Then a twelve-to-sixteen-beat storyboard. Then the
local voice narrates it, beat by beat, and the real audio durations
become the subtitle timings. Finally ffmpeg renders the vertical
video and burns the subtitles in."

### 1:35–2:10 — The output
[Screen: play `final.mp4` — show ~20 seconds with sound on; then open
`publish_pack.md`.]

VO: "And here is the finished short — narrated, subtitled,
phone-ready. Plus a publish pack: title, caption, hashtags, and the
closing question that drives comments. Theme in, video out."

### 2:10–2:40 — Why Frankenstein wins
[Screen: re-run ONE stage live —
`python -m src.render_stage --run-dir output/<run_id>` — then show
`status.json`.]

VO: "Because every stage writes its artifacts to disk, I can re-run
just the render, swap the voice, or fix the script — without paying
for the whole pipeline again. Each body part is replaceable. That is
the Frankenstein idea, working for a creator instead of against one."

### 2:40–2:55 — Close
[Screen: the run folder with all artifacts; end card with repo URL.]

VO: "MythForge — one theme in, one story out. The code, the spec, and
the stitches are all public on GitHub. Thanks for watching."

## Production notes [不念]

- Record the live run at 1× speed; if a stage stalls, cut to the
  pre-run backup folder (do not fake the terminal output).
- Keep the played clip segment ≤ 25 s to stay under 3:00 total.
- Captions: burn English captions on the demo video itself for
  accessibility; the Chinese notes above are not part of the video.
- End card must show: project name, "Kiroween — Frankenstein
  category", and the GitHub repo URL.
