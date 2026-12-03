"""Stdlib-only mock tests: fake `requests`, fake tts/ffprobe/ffmpeg scripts."""
import json
import os
import stat
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import config, llm_client, pipeline, storyboard_stage, subtitle_stage  # noqa: E402
from src.config import StageError  # noqa: E402

SENTENCES = {
    "hook": ["You scroll past a hundred goals today.", "He chose one impossible goal."],
    "want": ["Old Yu wanted a road through two mountains.", "His family wanted to see the market."],
    "obstacle": ["The mountains were huge, and the stones were heavy.", "Nobody had ever moved them."],
    "escalation": ["Winter came early.", "His basket cracked."],
    "twist": ["A wise man laughed at him.", "Old Yu only smiled and kept digging."],
    "near_success_failure": ["One peak finally cracked.", "Then a landslide buried the path."],
    "choice_with_cost": ["He could quit or begin again.", "He sent his youngest home and stayed."],
    "concrete_ending": ["A single basket rested on the ridge.", "Its handle still creaked."],
}


def make_script(sentence_scale=1):
    beats = [{"role": r, "text": " ".join(s * sentence_scale)} for r, s in SENTENCES.items()]
    return {"title": "The Mountain Mover", "hook": beats[0]["text"], "beats": beats,
            "closing_question": "Would you have kept digging?"}


def fake_requests(responses):
    mod = types.ModuleType("requests")
    calls = []

    class Resp:
        def __init__(self, content):
            self.status_code = 200
            self.text = content
            self._c = content

        def json(self):
            return {"choices": [{"message": {"content": self._c}}]}

    def post(url, headers=None, json=None, timeout=None):
        calls.append({"url": url, "headers": headers, "body": json})
        return Resp(responses.pop(0))

    mod.post = post
    mod.calls = calls
    return mod


def write_exec(path, body):
    path.write_text("#!/usr/bin/env python3\n" + body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


FAKE_TTS = """import sys
args = sys.argv[1:]
if "--text" in args:
    text = args[args.index("--text") + 1]; out = args[args.index("--out") + 1]
else:
    sys.exit(1)
open(out, "w").write("dur=%.2f" % (len(text.split()) / 2.5))
"""
FAKE_FFPROBE = """import sys, json
from pathlib import Path
p = Path(sys.argv[-1])
if p.suffix == ".mp4":
    sb = json.loads((p.parent / "storyboard.json").read_text())
    d = sum(b["seconds"] for b in sb)
    print(json.dumps({"streams": [{"codec_type": "video", "width": 1080, "height": 1920},
                                  {"codec_type": "audio"}], "format": {"duration": str(d)}}))
else:
    d = float(p.read_text().split("=")[1])
    print(json.dumps({"format": {"duration": str(d)}}))
"""
FAKE_FFMPEG = """import sys
open(sys.argv[-1], "w").write("fake")
"""


class MockPipelineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.bin = t / "bin"
        self.bin.mkdir()
        write_exec(self.bin / "tts", FAKE_TTS)
        write_exec(self.bin / "ffprobe", FAKE_FFPROBE)
        write_exec(self.bin / "ffmpeg", FAKE_FFMPEG)
        self.old_path = os.environ["PATH"]
        os.environ["PATH"] = f"{self.bin}{os.pathsep}{self.old_path}"
        self.cfg = config.Config(llm_base_url="http://x/v1", llm_api_key="TESTKEY-NOT-REAL",
                                 llm_model="m", tts_bin=str(self.bin / "tts"),
                                 output_root=str(t / "out"), assets_dir=str(t / "assets"))
        llm_client.time.sleep = lambda s: None

    def tearDown(self):
        os.environ["PATH"] = self.old_path
        sys.modules.pop("requests", None)
        self.tmp.cleanup()

    def test_config_defaults_and_no_key_leak(self):
        env = Path(self.tmp.name) / ".env"
        env.write_text('# c\nLLM_API_KEY="abc123secret"\nLLM_MODEL=m\n')
        cfg = config.load_config(env)
        self.assertEqual(cfg.tts_bin, "/opt/hatch/bin/tts")
        self.assertEqual(cfg.output_root, "output")
        self.assertNotIn("abc123secret", repr(cfg))
        self.assertNotIn("abc123secret", str(cfg))

    def test_chat_json_fence_and_repair(self):
        sys.modules["requests"] = fake_requests(["```json\n{\"ok\": true}\n```"])
        self.assertEqual(llm_client.chat_json([{"role": "user", "content": "x"}], self.cfg), {"ok": True})
        sys.modules["requests"] = fake_requests(["not json", '{"ok": true}'])
        self.assertEqual(llm_client.chat_json([{"role": "user", "content": "x"}], self.cfg), {"ok": True})
        sys.modules["requests"] = fake_requests(["bad", "still bad"])
        with self.assertRaises(StageError):
            llm_client.chat_json([{"role": "user", "content": "x"}], self.cfg)

    def test_full_pipeline_chinese_theme(self):
        req = fake_requests([json.dumps(make_script(1))])
        sys.modules["requests"] = req
        # 16 sentences total: within 12-16, no assist call
        run_dir = Path(self.cfg.output_root) / pipeline.make_run_id("月老红线")
        self.assertIn("myth-", run_dir.name)
        code = pipeline.run_pipeline("月老红线", run_dir, self.cfg)
        self.assertEqual(code, 0)
        for name in ["input.json", "script.json", "script.txt", "storyboard.json", "subtitles.srt",
                     "subtitles.ass", "final.mp4", "publish_pack.md", "status.json"]:
            self.assertTrue((run_dir / name).is_file(), name)
        self.assertEqual(len(req.calls), 1)
        self.assertNotIn("TESTKEY", (run_dir / "status.json").read_text())
        status = json.loads((run_dir / "status.json").read_text())
        self.assertEqual(status["status"], "done")
        self.assertTrue(status["render_verify"]["ok"])
        sb = json.loads((run_dir / "storyboard.json").read_text())
        self.assertTrue(12 <= len(sb) <= 16)
        self.assertTrue(all(b["seconds"] > 0 and b["visual"] and b["narration"] for b in sb))
        ass = (run_dir / "subtitles.ass").read_text()
        self.assertIn("PlayResX: 1080", ass)
        self.assertIn("PlayResY: 1920", ass)
        pack = (run_dir / "publish_pack.md").read_text()
        self.assertIn("Julian Vance", pack)
        self.assertNotIn("\u2014", pack)
        self.assertLessEqual(len(pack.split("## Title\n\n")[1].split("\n")[0]), 80)
        # SRT contiguous, covers total audio
        srt = (run_dir / "subtitles.srt").read_text()
        total = sum(b["seconds"] for b in sb)
        times = [l for l in srt.splitlines() if "-->" in l]
        self.assertTrue(times[0].startswith("00:00:00,000"))
        ends = [t.split(" --> ")[1] for t in times]
        starts = [t.split(" --> ")[0] for t in times]
        self.assertEqual(starts[1:], ends[:-1])
        h, m, rest = ends[-1].split(":")
        s, ms = rest.split(",")
        self.assertAlmostEqual(int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000, total, delta=0.05)

    def test_storyboard_assist_when_few_sentences(self):
        run_dir = Path(self.tmp.name) / "run"
        run_dir.mkdir()
        short = {"title": "t", "hook": "h", "closing_question": "q?",
                 "beats": [{"role": r, "text": s[0]} for r, s in SENTENCES.items()]}
        (run_dir / "script.json").write_text(json.dumps(short))
        words = " ".join(s[0] for s in SENTENCES.values()).split()
        n = len(words)
        chunks = [" ".join(words[n * i // 13: n * (i + 1) // 13]) for i in range(13)]
        assisted = {"beats": [{"role": "hook", "narration": c, "visual": "a scene"} for c in chunks]}
        sys.modules["requests"] = fake_requests([json.dumps(assisted)])
        out = storyboard_stage.run(run_dir, self.cfg)
        self.assertEqual(len(out["beats"]), 13)
        self.assertTrue(out["beats"][0]["visual"].startswith("Watercolor"))

    def test_storyboard_assist_rewrite_rejected(self):
        run_dir = Path(self.tmp.name) / "run"
        run_dir.mkdir()
        short = {"title": "t", "hook": "h", "closing_question": "q?",
                 "beats": [{"role": r, "text": s[0]} for r, s in SENTENCES.items()]}
        (run_dir / "script.json").write_text(json.dumps(short))
        assisted = {"beats": [{"role": "hook", "narration": f"Sentence {i}.", "visual": "a scene"}
                              for i in range(13)]}
        sys.modules["requests"] = fake_requests([json.dumps(assisted)])
        with self.assertRaises(StageError):
            storyboard_stage.run(run_dir, self.cfg)

    def test_validate_script_rejects_bad_types(self):
        from src import script_stage
        bad = make_script()
        bad["closing_question"] = None
        with self.assertRaises(StageError):
            script_stage.validate_script(bad)

    def test_storyboard_merges_over_16(self):
        run_dir = Path(self.tmp.name) / "run"
        run_dir.mkdir()
        (run_dir / "script.json").write_text(json.dumps(make_script(2)))
        out = storyboard_stage.run(run_dir, self.cfg)
        self.assertEqual(len(out["beats"]), 16)

    def test_tts_missing_binary_stops(self):
        cfg = config.Config(**{**self.cfg.__dict__, "tts_bin": "/nonexistent/tts"})
        run_dir = Path(self.tmp.name) / "run"
        run_dir.mkdir()
        (run_dir / "storyboard.json").write_text("[]")
        from src import tts_stage
        with self.assertRaises(StageError) as cm:
            tts_stage.run(run_dir, cfg)
        self.assertEqual(cm.exception.stage, "tts")

    def test_empty_theme_usage_error(self):
        self.assertEqual(pipeline.main(["--theme", "  "]), 2)

    def test_subtitle_wrap(self):
        for lines in subtitle_stage.chunk_text("word " * 40):
            self.assertLessEqual(len(lines), 2)
            self.assertTrue(all(len(l) <= 28 for l in lines))

    def test_thumbnail_stage_builds_png(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        from src import thumbnail_stage
        run_dir = Path(self.tmp.name) / "run"
        (run_dir / "frames").mkdir(parents=True)
        (run_dir / "script.json").write_text(json.dumps(
            {"title": "The Mountain Mover", "beats": [], "closing_question": "q?"}))
        beats = [{"index": 1, "role": "hook"}, {"index": 2, "role": "twist"}]
        (run_dir / "storyboard.json").write_text(json.dumps(beats))
        Image.new("RGB", (1080, 1920), (40, 70, 100)).save(run_dir / "frames" / "frame_02.png")
        out = thumbnail_stage.run(run_dir, self.cfg)
        self.assertEqual(out["base_frame"], "frame_02.png")  # twist beat wins
        thumb = run_dir / "thumbnail.png"
        self.assertTrue(thumb.is_file())
        with Image.open(thumb) as im:
            self.assertEqual(im.size, (1080, 1920))
        status = json.loads((run_dir / "status.json").read_text())
        self.assertEqual(status["thumbnail"]["title"], "The Mountain Mover")

    def test_thumbnail_missing_artifacts_raises(self):
        from src import thumbnail_stage
        run_dir = Path(self.tmp.name) / "empty"
        run_dir.mkdir()
        with self.assertRaises(StageError):
            thumbnail_stage.run(run_dir, self.cfg)


if __name__ == "__main__":
    unittest.main()
