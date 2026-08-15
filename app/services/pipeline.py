# -*- coding: utf-8 -*-
"""小说/故事流水线 - 最终修复版"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from loguru import logger

from app.config import config
from app.services import voice
from app.services.image_generator import ImageGenerator
from app.services.llm import _generate_response
from app.utils import utils


def _import_moviepy() -> tuple:
    """兼容 moviepy 1.x / 2.x"""
    try:
        from moviepy import (
            AudioFileClip,
            CompositeVideoClip,
            ImageClip,
            concatenate_videoclips,
        )
        return ImageClip, AudioFileClip, concatenate_videoclips, CompositeVideoClip
    except Exception:
        from moviepy.editor import (
            AudioFileClip,
            CompositeVideoClip,
            ImageClip,
            concatenate_videoclips,
        )
        return ImageClip, AudioFileClip, concatenate_videoclips, CompositeVideoClip


def _with_duration(clip, duration):
    try:
        return clip.with_duration(duration)
    except Exception:
        return clip.set_duration(duration)


def _with_audio(video_clip, audio_clip):
    try:
        return video_clip.with_audio(audio_clip)
    except Exception:
        return video_clip.set_audio(audio_clip)


def _write_videofile(clip, output_path, fps=24, has_audio=True):
    kwargs = {
        "codec": "libx264",
        "audio_codec": "aac" if has_audio else None,
        "fps": fps,
        "threads": 4,
    }
    try:
        clip.write_videofile(output_path, logger=None, **kwargs)
    except TypeError:
        clip.write_videofile(output_path, **kwargs)


def generate_subtitles(script: str, duration: float, output_srt: Optional[str] = None) -> str:
    """生成带时间戳的 SRT 字幕"""
    if not script or duration <= 0:
        return ""
    lines = [line.strip() for line in script.splitlines() if line.strip()]
    if not lines:
        lines = [script.strip()]
    chunk = duration / len(lines)
    blocks = []
    for i, line in enumerate(lines):
        start = i * chunk
        end = duration if i == len(lines) - 1 else (i + 1) * chunk
        blocks.append(utils.text_to_srt(i + 1, line, start, end))
    content = "\n".join(blocks) + "\n"
    if output_srt:
        with open(output_srt, "w", encoding="utf-8") as f:
            f.write(content)
        logger.info(f"SRT 生成完成: {output_srt}")
    return content


def add_video_effects(video_path: str, script: str, output_path: str) -> str:
    """添加转场、文字、特效"""
    if not config.app.get("story_enable_video_effects", True):
        return video_path
    try:
        ImageClip, AudioFileClip, concatenate_videoclips, CompositeVideoClip = _import_moviepy()
        from moviepy import VideoFileClip, TextClip, vfx

        clip = VideoFileClip(video_path)
        try:
            clip = clip.with_effects([vfx.FadeIn(0.6), vfx.FadeOut(0.6)])
        except Exception:
            pass

        if script:
            title = "".join(script.strip().split()[:18])
            try:
                text_clip = (
                    TextClip(
                        text=title,
                        font_size=42,
                        color="white",
                        method="caption",
                        size=(int(clip.w * 0.9), None),
                    )
                    .with_duration(min(2.5, float(clip.duration or 2.5)))
                    .with_position(("center", "bottom"))
                )
                clip = CompositeVideoClip([clip, text_clip])
            except Exception:
                pass

        _write_videofile(clip, output_path, fps=24, has_audio=clip.audio is not None)
        try:
            clip.close()
        except Exception:
            pass
        logger.success(f"视频特效完成: {output_path}")
        return output_path
    except Exception as e:
        logger.warning(f"视频特效添加失败: {e}")
        return video_path


def generate_final_video(video_path: str, script: str = "") -> str:
    if not video_path:
        return video_path
    output_path = video_path.replace(".mp4", "_final.mp4")
    return add_video_effects(video_path, script, output_path)


class StoryToVideoPipeline:
    def __init__(self):
        self.image_generator = ImageGenerator()
        self.default_scene_duration = float(config.app.get("story_scene_duration", 4.0) or 4.0)
        self.min_scene_duration = float(config.app.get("story_min_scene_duration", 2.0) or 2.0)
        self.max_scene_duration = float(config.app.get("story_max_scene_duration", 8.0) or 8.0)
        self.enable_subtitle = bool(config.app.get("story_enable_subtitle", True))
        self.enable_effects = bool(config.app.get("story_enable_video_effects", True))

    def generate_story_to_images(
        self,
        story_text: str,
        num_scenes: int = 6,
        save_dir: Optional[str] = None,
        use_references: Optional[bool] = None,
    ) -> List[str]:
        if not story_text or not story_text.strip():
            raise ValueError("story_text is empty")
        num_scenes = max(1, min(int(num_scenes or 6), 20))
        if not save_dir:
            save_dir = utils.storage_dir("story_images", create=True)
        os.makedirs(save_dir, exist_ok=True)
        return self.image_generator.generate_images_from_story(
            story_text=story_text,
            num_scenes=num_scenes,
            save_dir=save_dir,
            use_references=use_references,
        )

    def generate_story_images_consistent(
        self,
        story_text: str,
        num_scenes: int = 6,
        save_dir: Optional[str] = None,
        use_references: Optional[bool] = None,
    ):
        if not save_dir:
            save_dir = utils.storage_dir("story_images", create=True)
        os.makedirs(save_dir, exist_ok=True)
        return self.image_generator.generate_story_images_consistent(
            story_text=story_text,
            num_scenes=num_scenes,
            save_dir=save_dir,
            use_references=use_references,
        )

    def generate_video_script(self, story_text: str, num_scenes: int = 6) -> str:
        prompt = f"""
你是专业短视频脚本编剧。请根据下面的小说/故事，生成一段适合口播的视频文案。
要求：1. 文案连贯、有画面感 2. 对应 {num_scenes} 个画面 3. 只返回正文
小说：{story_text}
"""
        try:
            script = (_generate_response(prompt) or "").strip()
            return script or story_text[:500]
        except Exception:
            return story_text[:500]

    def generate_audio(self, script: str, voice_name: str = "", voice_rate: float = 1.0, output_file: Optional[str] = None) -> str:
        if not output_file:
            output_file = os.path.join(utils.storage_dir("story_audio", create=True), "story_audio.mp3")
        os.makedirs(os.path.dirname(output_file) or ".", exist_ok=True)
        if not voice_name:
            voice_name = config.app.get("story_voice_name", "zh-CN-XiaoxiaoNeural")
        sub_maker = voice.tts(text=script, voice_name=voice.parse_voice_name(voice_name), voice_rate=voice_rate, voice_file=output_file)
        if not sub_maker or not os.path.exists(output_file):
            raise RuntimeError("TTS audio generation failed")
        return output_file

    def _calc_scene_durations(self, num_images: int, audio_duration: Optional[float]) -> List[float]:
        if num_images <= 0:
            return []
        if audio_duration and audio_duration > 0:
            base = audio_duration / num_images
            base = max(self.min_scene_duration, base)
            durations = [base] * num_images
            total = base * num_images
            durations[-1] = max(self.min_scene_duration, durations[-1] + (audio_duration - total))
            return durations
        return [self.default_scene_duration] * num_images

    def generate_images_to_video(self, image_paths: List[str], script: str = "", audio_path: Optional[str] = None, output_path: Optional[str] = None, fps: int = 24, enable_subtitle: Optional[bool] = None) -> str:
        if not image_paths:
            raise ValueError("image_paths is empty")
        ImageClip, AudioFileClip, concatenate_videoclips, CompositeVideoClip = _import_moviepy()
        resolved = [utils.storage_url_to_path(p) for p in image_paths]
        valid_images = [p for p in resolved if p and os.path.exists(p) and os.path.getsize(p) > 0]
        if not valid_images:
            raise RuntimeError("no valid image files")
        audio_clip = None
        audio_duration = None
        if audio_path and os.path.exists(audio_path):
            try:
                audio_clip = AudioFileClip(audio_path)
                audio_duration = float(audio_clip.duration)
            except Exception:
                audio_clip = None
        durations = self._calc_scene_durations(len(valid_images), audio_duration)
        clips = [_with_duration(ImageClip(path), float(d)) for path, d in zip(valid_images, durations)]
        final_video = concatenate_videoclips(clips, method="compose")
        if audio_clip is not None:
            final_video = _with_audio(final_video, audio_clip)
        use_subtitle = self.enable_subtitle if enable_subtitle is None else bool(enable_subtitle)
        if use_subtitle and script and audio_duration:
            srt_path = output_path.rsplit(".", 1)[0] if output_path else None
            generate_subtitles(script, audio_duration, srt_path)
            try:
                from moviepy.video.tools.subtitles import SubtitlesClip
                def _txt(txt):
                    try:
                        from moviepy import TextClip
                        return TextClip(text=txt, font_size=36, color="white", method="caption", size=(final_video.w * 0.9, None))
                    except Exception:
                        from moviepy.editor import TextClip
                        return TextClip(txt, fontsize=36, color="white")
                sub_clip = SubtitlesClip(srt_path, make_textclip=_txt)
                final_video = CompositeVideoClip([final_video, sub_clip.with_position(("center", "bottom"))])
            except Exception:
                pass
        if not output_path:
            output_path = os.path.join(utils.storage_dir("story_videos", create=True), "story_video.mp4")
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        _write_videofile(final_video, output_path, fps=fps, has_audio=audio_clip is not None)
        try:
            final_video.close()
            if audio_clip: audio_clip.close()
            for c in clips: c.close()
        except Exception:
            pass
        logger.success(f"视频生成完成: {output_path}")
        return output_path

    def run_images_to_video(self, story_text: str, image_paths: List[str], voice_name: str = "", voice_rate: float = 1.0, task_id: Optional[str] = None, enable_subtitle: Optional[bool] = None, enable_effects: Optional[bool] = None) -> Dict[str, Any]:
        if not image_paths:
            raise ValueError("image_paths is empty")
        work_dir = utils.task_dir(task_id) if task_id else utils.storage_dir("story_pipeline", create=True)
        os.makedirs(work_dir, exist_ok=True)
        script = self.generate_video_script(story_text or "", num_scenes=len(image_paths))
        script_file = os.path.join(work_dir, "script.txt")
        with open(script_file, "w", encoding="utf-8") as f:
            f.write(script)
        audio_path = os.path.join(work_dir, "audio.mp3")
        try:
            audio_path = self.generate_audio(script, voice_name, voice_rate, audio_path)
        except Exception as e:
            logger.warning(f"audio skipped: {e}")
            audio_path = None
        video_path = os.path.join(work_dir, "final.mp4")
        video_path = self.generate_images_to_video(image_paths, script, audio_path, video_path, enable_subtitle=enable_subtitle)
        do_effects = self.enable_effects if enable_effects is None else bool(enable_effects)
        if do_effects:
            try:
                video_path = generate_final_video(video_path, script)
            except Exception:
                pass
        return {"images": image_paths, "video_script": script, "audio": audio_path, "final_video": video_path, "work_dir": work_dir, "status": "completed"}

    def run_full_pipeline(self, story_text: str, num_scenes: int = 6, voice_name: str = "", voice_rate: float = 1.0, task_id: Optional[str] = None, enable_subtitle: Optional[bool] = None, enable_effects: Optional[bool] = None) -> Dict[str, Any]:
        if not story_text or not story_text.strip():
            raise ValueError("story_text is empty")
        work_dir = utils.task_dir(task_id) if task_id else utils.storage_dir("story_pipeline", create=True)
        os.makedirs(work_dir, exist_ok=True)
        image_dir = os.path.join(work_dir, "images")
        os.makedirs(image_dir, exist_ok=True)
        images = self.generate_story_to_images(story_text, num_scenes, image_dir)
        result = self.run_images_to_video(story_text, images, voice_name, voice_rate, task_id, enable_subtitle, enable_effects)
        result["images"] = images
        result["work_dir"] = work_dir
        return result

    def run_as_task(self, task_id: str, story_text: str, num_scenes: int = 6, **kwargs) -> Dict[str, Any]:
        result = self.run_full_pipeline(story_text, num_scenes, task_id=task_id, **kwargs)
        result["task_id"] = task_id
        return result


def generate_images_from_story(
    story_text: str,
    num_scenes: int = 6,
    use_references: Optional[bool] = None,
) -> List[str]:
    pipeline = StoryToVideoPipeline()
    return pipeline.generate_story_to_images(
        story_text, num_scenes, use_references=use_references
    )
