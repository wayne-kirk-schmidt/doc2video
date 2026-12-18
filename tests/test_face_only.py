import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import face_crop
import face_only
import pilot


class FaceOnlyTest(unittest.TestCase):
    def test_crop_is_square_and_inside_frame(self):
        x, y, width, height = face_crop.square_crop([(4, 7), (130, 142)], 200, 150, 0.30)
        self.assertEqual(width, height)
        self.assertLessEqual(x + width, 200)
        self.assertLessEqual(y + height, 150)
        self.assertTrue(all(n % 2 == 0 for n in (x, y, width, height)))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_cli_with_registered_capture_and_fixture_worker(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            movie = root / "input.mov"
            text = root / "input.txt"
            text.write_text("Use my test voice.", encoding="utf-8")
            pilot.check(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                         "color=blue:s=320x240:r=25:d=2", "-f", "lavfi", "-i",
                         "sine=frequency=400:duration=2", "-c:v", "libx264", "-c:a", "aac",
                         "-shortest", movie])
            data = root / "private"
            pilot.check([sys.executable, pilot.ROOT / "pilot.py", "--data", data, "capture",
                         movie, text, "--id", "fixture-v1", "--portrait-at", "0.3",
                         "--register-self"])
            worker = root / "worker"
            scripts = worker / "upstream/scripts"
            scripts.mkdir(parents=True)
            (worker / ".venv/bin").mkdir(parents=True)
            (worker / ".venv/bin/python").symlink_to(Path(sys.executable).resolve())
            model = worker / "upstream/models/musetalkV15"
            model.mkdir(parents=True)
            (model / "unet.pth").write_text("fixture", encoding="utf-8")
            (scripts / "inference.py").write_text(
                'import json, pathlib, subprocess, sys\n'
                'a=sys.argv; cfg=json.loads(pathlib.Path(a[a.index("--inference_config")+1]).read_text())\n'
                'd=pathlib.Path(a[a.index("--result_dir")+1])/"v15"; d.mkdir(parents=True)\n'
                'for t in cfg.values():\n'
                '    subprocess.run(["ffmpeg","-v","error","-stream_loop","-1","-i",t["video_path"],"-i",t["audio_path"],"-shortest","-c:v","libx264","-c:a","aac",str(d/t["result_name"])],check=True)\n',
                encoding="utf-8")
            out = root / "result"
            pilot.check([sys.executable, pilot.ROOT / "face_only.py", "--audio", movie,
                         "--language", "da", "--data", data, "--profile", "fixture-v1",
                         "--musetalk", worker, "--reference-start", "0.2", "--reference-seconds",
                         "1", "--crop", "40:20:180:180", "--video-offset-ms", "-80",
                         "--alpha", "-o", out])
            manifest = json.loads((out / "face-manifest.json").read_text())
            self.assertEqual(manifest["timing"]["crop"], [40, 20, 180, 180])
            self.assertEqual(manifest["timing"]["video_offset_ms"], -80)
            self.assertEqual(manifest["audio_source"], "provided")
            self.assertAlmostEqual(manifest["timing"]["muxed_video_seconds"],
                                   manifest["timing"]["muxed_audio_seconds"], delta=0.08)
            for name, digest in manifest["files"].items():
                self.assertEqual(pilot.sha(out / name), digest)
            alpha = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(out / "face-alpha.mov"),
                                             "-vf", "alphaextract,format=gray", "-frames:v", "1",
                                             "-f", "rawvideo", "-"])
            self.assertLess(alpha[0], 4)
            self.assertGreater(alpha[90 * 180 + 90], 250)

    def test_danish_text_reports_backend_limit(self):
        result = subprocess.run([sys.executable, str(pilot.ROOT / "face_only.py"),
                                 "--text-file", "unused.txt", "--language", "da",
                                 "-o", "unused-project"], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Supply a Danish recording", result.stderr)
