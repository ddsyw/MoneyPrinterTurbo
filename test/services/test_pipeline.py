# -*- coding: utf-8 -*-
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from app.services import pipeline as pl
from app.services.image_generator import _create_placeholder_image, _extract_json_payload
from app.services.pipeline import StoryToVideoPipeline, generate_subtitles


class TestStoryPipeline(unittest.TestCase):
    def test_import_moviepy(self):
        ImageClip, AudioFileClip, concatenate_videoclips, CompositeVideoClip = pl._import_moviepy()
        self.assertIsNotNone(ImageClip)
        self.assertIsNotNone(AudioFileClip)
        self.assertIsNotNone(concatenate_videoclips)
        self.assertIsNotNone(CompositeVideoClip)

    def test_extract_json_payload(self):
        raw = '```json\n["a", "b", "c"]\n```'
        data = _extract_json_payload(raw)
        self.assertEqual(data, ["a", "b", "c"])

    def test_create_placeholder_image(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "s1.png")
            out = _create_placeholder_image(path, "一只会编程的猫", 0, "512x512")
            self.assertTrue(os.path.exists(out))
            self.assertGreater(os.path.getsize(out), 0)

    def test_generate_subtitles(self):
        with tempfile.TemporaryDirectory() as td:
            srt = os.path.join(td, "a.srt")
            content = generate_subtitles("春天来了。花开了。鸟在唱歌。", 9.0, srt)
            self.assertIn("-->", content)
            self.assertTrue(os.path.exists(srt))
            self.assertIn("00:", content)

    def test_calc_scene_durations(self):
        pipe = StoryToVideoPipeline()
        d1 = pipe._calc_scene_durations(3, None)
        self.assertEqual(len(d1), 3)
        d2 = pipe._calc_scene_durations(4, 12.0)
        self.assertEqual(len(d2), 4)
        self.assertAlmostEqual(sum(d2), 12.0, places=5)

    def test_images_to_video_offline(self):
        with tempfile.TemporaryDirectory() as td:
            images = []
            for i in range(3):
                p = os.path.join(td, f"img_{i}.png")
                _create_placeholder_image(p, f"scene {i}", i, "640x360")
                images.append(p)

            pipe = StoryToVideoPipeline()
            out = os.path.join(td, "out.mp4")
            # disable subtitle burn requiring fonts; still generate video from images
            video = pipe.generate_images_to_video(
                image_paths=images,
                script="测试旁白。第二句。",
                audio_path=None,
                output_path=out,
                fps=12,
                enable_subtitle=False,
            )
            self.assertTrue(os.path.exists(video))
            self.assertGreater(os.path.getsize(video), 1000)

    def test_run_images_to_video_with_mocked_tts_script(self):
        with tempfile.TemporaryDirectory() as td:
            images = []
            for i in range(2):
                p = os.path.join(td, f"img_{i}.png")
                _create_placeholder_image(p, f"scene {i}", i, "640x360")
                images.append(p)

            pipe = StoryToVideoPipeline()

            def fake_script(story_text, num_scenes=6):
                return "这是测试文案，用于视频合成。"

            def fake_audio(script, voice_name="", voice_rate=1.0, output_file=None):
                # no audio
                raise RuntimeError("skip tts in unit test")

            with patch.object(pipe, "generate_video_script", side_effect=fake_script), patch.object(
                pipe, "generate_audio", side_effect=fake_audio
            ):
                result = pipe.run_images_to_video(
                    story_text="一只会编程的猫",
                    image_paths=images,
                    task_id=None,
                    enable_subtitle=False,
                    enable_effects=False,
                )
            self.assertEqual(result["status"], "completed")
            self.assertTrue(os.path.exists(result["final_video"]))
            self.assertGreater(os.path.getsize(result["final_video"]), 1000)


if __name__ == "__main__":
    unittest.main()
