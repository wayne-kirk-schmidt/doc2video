import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mac_poc
import pilot


class MacAdapterTest(unittest.TestCase):
    def test_musetalk_receives_local_scene_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            voice = root / "voice"
            voice.mkdir()
            (voice / "s0001.wav").write_bytes(b"fixture speech")
            output = root / "avatars"
            output.mkdir()

            def fake_worker(command, **kwargs):
                config_file = Path(command[command.index("--inference_config") + 1])
                config = json.loads(config_file.read_text())
                scene = config["s0001"]
                self.assertEqual(Path(scene["audio_path"]).read_bytes(), b"fixture speech")
                self.assertEqual(scene["result_name"], "s0001.mp4")
                self.assertEqual(kwargs["env"]["HF_HUB_OFFLINE"], "1")
                result_dir = Path(command[command.index("--result_dir") + 1]) / "v15"
                result_dir.mkdir(parents=True)
                (result_dir / scene["result_name"]).write_bytes(b"fixture video")

            with patch.object(pilot, "check"), patch.object(
                mac_poc.subprocess, "run", side_effect=fake_worker
            ), patch.object(pilot, "probe", return_value={"streams": [{"codec_type": "video"}]}):
                mac_poc.animate_scenes(
                    {"segments": [{"id": "s0001"}]}, voice,
                    root / "source.mov", root, output,
                )
            self.assertEqual((output / "s0001.mp4").read_bytes(), b"fixture video")
