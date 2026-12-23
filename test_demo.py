import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import demo
import obs


class Demo(unittest.TestCase):
    def test_no_arguments_show_help_without_loading_settings(self):
        output = io.StringIO()
        with (
            patch("sys.argv", ["demo"]),
            contextlib.redirect_stdout(output),
            patch.object(demo, "settings") as settings,
        ):
            demo.main()
        settings.assert_not_called()
        for text in ("demo render", "demo list", "live", "transcribe", "Examples"):
            self.assertIn(text, output.getvalue())

    def test_example_uses_the_bundled_tape(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            contextlib.chdir(tmp),
            patch.object(demo, "settings", return_value={}),
            patch.object(demo, "capture") as capture,
        ):
            Path("example.tape").write_text("untrusted")
            with patch("sys.argv", ["demo", "render"]):
                demo.main()
            self.assertEqual(
                capture.call_args.args[0].source,
                Path(demo.__file__).with_name("example.tape"),
            )
            with patch("sys.argv", ["demo", "render", "other.tape"]):
                demo.main()
            self.assertEqual(capture.call_args.args[0].source, Path("other.tape"))

    def test_timing(self):
        cues = [dict(start=59.9999, end=3612.015, text="first line")]
        self.assertIn("00:01:00,000 --> 01:00:12,015", demo.captions(cues, "srt"))
        self.assertTrue(
            demo.captions(cues, "vtt").startswith("WEBVTT\n\n1\n00:01:00.000")
        )
        with self.assertRaises(ValueError):
            demo.captions([], "srt")

    def test_script(self):
        snapshot = {"base16": {f"base{i:02X}": f"#{i:06x}" for i in range(16)}}
        config = dict(font="Mono", size=28, fps=30, width=1920, height=1080)
        script = demo.tape('Type "echo demo"', config, snapshot)
        self.assertIn('"background": "#000000"', script)
        self.assertIn('"blue": "#00000d"', script)
        for line in ["Output other.gif", " Source external.tape", "Set Theme abc"]:
            with self.assertRaises(ValueError):
                demo.tape(line, config, snapshot)

    def test_authenticated_session(self):
        with patch("obs.websocket.WebSocket") as socket:
            socket.recv.side_effect = [
                json.dumps(
                    dict(
                        op=0, d=dict(authentication=dict(salt="salt", challenge="test"))
                    )
                ),
                json.dumps(dict(op=2, d={})),
            ]
            obs.identify(socket, "fixture-password")
            message = socket.send.call_args.args[0]
            self.assertNotIn("fixture-password", message)
            self.assertEqual(json.loads(message)["op"], 1)
            socket.recv.side_effect = [json.dumps(dict(op=0, d={}))]
            with self.assertRaises(ValueError):
                obs.identify(socket, "unused")

    def test_record(self):
        with (
            patch.object(
                obs,
                "call",
                side_effect=[
                    {"outputActive": False},
                    {"currentProgramSceneName": "T"},
                    {"currentProfileName": "T"},
                    {},
                    {"outputPath": "/test.mkv"},
                ],
            ) as call,
            patch("builtins.input", side_effect=["record", KeyboardInterrupt()]),
        ):
            self.assertEqual(
                obs.record(None, dict(scene="T", profile="T")), Path("/test.mkv")
            )
            self.assertEqual(
                [c.args[1] for c in call.call_args_list][-2:],
                ["StartRecord", "StopRecord"],
            )
        with (
            patch.object(obs, "call", return_value={"outputActive": True}) as call,
            self.assertRaises(ValueError),
        ):
            obs.record(None, {})
        self.assertEqual(call.call_count, 1)
        with (
            patch.object(
                obs,
                "call",
                side_effect=[
                    {"outputActive": False},
                    {"currentProgramSceneName": "desktop"},
                    {"currentProfileName": "T"},
                ],
            ) as call,
            self.assertRaises(ValueError),
        ):
            obs.record(None, dict(scene="T", profile="T"))
        self.assertEqual(call.call_count, 3)

    def test_ingest_retry(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, {"XDG_DATA_HOME": tmp, "XDG_CONFIG_HOME": tmp}),
        ):
            (Path(tmp) / "terminal-demos").mkdir()
            (Path(tmp) / "terminal-demos/config.toml").write_text('annotation="local"')
            source = Path(tmp) / "source.mp4"
            demo.ffmpeg("-f", "lavfi", "-i", "color=s=128x128:d=0.25", source)
            with (
                patch("sys.argv", ["demo", "ingest", str(source)]),
                patch.object(demo, "apple", side_effect=ValueError("offline")),
            ):
                demo.main()
            (folder,) = demo.library().iterdir()
            meta = json.loads((folder / "metadata.json").read_text())
            self.assertEqual((folder / "source.mp4").read_bytes(), source.read_bytes())
            self.assertNotEqual(meta["video"], "source.mp4")
            self.assertEqual(meta["annotation"], "pending")
            self.assertFalse((folder / "captions.srt").exists())
            with (
                patch("sys.argv", ["demo", "annotate", meta["id"]]),
                patch.object(
                    demo,
                    "apple",
                    return_value=dict(
                        title="../Sample", outline=["Intro"], summary="Test", tags=[]
                    ),
                ),
            ):
                demo.main()
            self.assertTrue((folder / meta["video"]).is_file())
            self.assertEqual(
                json.loads((folder / "metadata.json").read_text())["title"], "../Sample"
            )
            self.assertEqual(demo.slug("../Sample"), "sample")
