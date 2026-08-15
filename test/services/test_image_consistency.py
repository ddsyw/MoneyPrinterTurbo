# -*- coding: utf-8 -*-
import os
import tempfile
import unittest
from unittest.mock import patch

from app.services.image_generator import (
    ImageGenerator,
    bind_names_to_refs,
    build_prompt_with_references,
    build_reference_annotations,
    normalize_asset_name,
    normalize_reference_paths,
    resolve_project_seed,
    resolve_style_anchor,
    _create_placeholder_image,
)


class TestImageConsistency(unittest.TestCase):
    def test_build_reference_annotations(self):
        refs = [
            {"name": "李明", "type": "role"},
            {"name": "雨巷", "type": "scene"},
        ]
        prefix, consistency = build_reference_annotations(refs)
        self.assertIn("@图1 为李明角色", prefix)
        self.assertIn("@图2 为雨巷场景", prefix)
        self.assertIn("@图1", consistency)
        self.assertIn("@图2", consistency)

    def test_bind_names_and_prompt(self):
        refs = [
            {"name": "李明", "type": "role", "file_path": "/tmp/a.png"},
            {"name": "雨巷", "type": "scene", "file_path": "/tmp/b.png"},
        ]
        body = bind_names_to_refs("李明站在雨巷中央", refs)
        self.assertEqual(body, "@图1站在@图2中央")
        prompt = build_prompt_with_references(
            "李明站在雨巷中央",
            refs,
            style="cinematic",
            negative_prompt="blurry",
        )
        self.assertIn("@图1 为李明角色", prompt)
        self.assertIn("【画面】", prompt)
        self.assertIn("@图1站在@图2中央", prompt)

    def test_normalize_reference_paths(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "a.png")
            _create_placeholder_image(p, "a", 0, "64x64")
            missing = os.path.join(td, "missing.png")
            out = normalize_reference_paths([p, missing, p, ""])
            self.assertEqual(out, [os.path.abspath(p)])

    def test_generate_image_with_refs_offline_placeholder(self):
        with tempfile.TemporaryDirectory() as td:
            ref = os.path.join(td, "ref.png")
            _create_placeholder_image(ref, "hero", 0, "128x128")
            gen = ImageGenerator()
            # force offline placeholder path
            gen.api_key = ""
            out = gen.generate_image(
                scene_desc="英雄站在城门前",
                index=0,
                seed=1,
                save_dir=td,
                reference_assets=[
                    {"name": "英雄", "type": "role", "file_path": ref},
                ],
                filename="scene.png",
            )
            self.assertTrue(os.path.exists(out))
            self.assertGreater(os.path.getsize(out), 0)

    def test_story_consistent_offline_with_mocked_llm(self):
        with tempfile.TemporaryDirectory() as td:
            gen = ImageGenerator()
            gen.api_key = ""

            fake_assets = [
                {"name": "阿宁", "type": "role", "desc": "黑发少女红衣"},
                {"name": "竹林", "type": "scene", "desc": "晨雾竹林"},
            ]
            fake_scenes = [
                {"prompt": "阿宁走在竹林中", "assets": ["阿宁", "竹林"]},
                {"prompt": "阿宁回望竹林尽头", "assets": ["阿宁", "竹林"]},
            ]

            with patch.object(gen, "_extract_story_assets", return_value=fake_assets), patch.object(
                gen, "_generate_scenes_with_assets", return_value=fake_scenes
            ):
                result = gen.generate_story_images_consistent(
                    story_text="阿宁走进竹林。",
                    num_scenes=2,
                    save_dir=td,
                    use_references=True,
                )

            self.assertEqual(len(result["assets"]), 2)
            self.assertEqual(len(result["scene_paths"]), 2)
            for a in result["assets"]:
                self.assertTrue(a.get("file_path"))
                self.assertTrue(os.path.exists(a["file_path"]))
            for p in result["scene_paths"]:
                self.assertTrue(os.path.exists(p))


    def test_normalize_and_style_seed_helpers(self):
        self.assertEqual(normalize_asset_name(" 李 明 "), "李明")
        self.assertEqual(normalize_asset_name("Li-Ming"), "liming")
        style = resolve_style_anchor("国风二次元", "cinematic, high quality")
        self.assertIn("国风二次元", style)
        self.assertIn("cinematic", style)
        s1 = resolve_project_seed(3, extra={}, config_seed=None)
        s2 = resolve_project_seed(3, extra={}, config_seed=None)
        self.assertEqual(s1, s2)
        self.assertEqual(resolve_project_seed(1, extra={"image_seed": 42}, config_seed=99), 42)

    def test_previous_ref_prompt_mentions_continuity(self):
        refs = [
            {"name": "李明", "type": "role"},
            {"name": "上一镜头", "type": "previous"},
        ]
        prompt = build_prompt_with_references(
            "李明转身离开",
            refs,
            style="cinematic",
            negative_prompt="blurry",
            art_style="水墨国风",
        )
        self.assertIn("上一镜头", prompt)
        self.assertIn("水墨国风", prompt)
        self.assertIn("连续", prompt)


if __name__ == "__main__":
    unittest.main()
