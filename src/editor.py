"""
Editor de vídeo usando MoviePy 2.x.
Cria vídeos profissionais com transições, legendas e efeitos visuais.
"""
import os
import numpy as np
from typing import List, Optional
from PIL import Image, ImageDraw, ImageFont

from moviepy import (
    VideoFileClip, AudioFileClip, ColorClip,
    CompositeVideoClip, ImageClip,
)
import moviepy.video.fx as vfx

from .models import FootageClip, VideoScript, VideoFormat, FORMAT_SPECS


class VideoEditor:
    """Edita e exporta vídeos profissionais em múltiplos formatos."""

    COLORS = {
        "accent":       (255, 80,  40),
        "title_text":   (255, 255, 255),
        "caption_text": (255, 255, 255),
    }

    def __init__(self):
        self._font_cache = {}

    # ─────────────────────────────────────────────────────────────
    # MÉTODO PRINCIPAL
    # ─────────────────────────────────────────────────────────────

    def create_video(
        self,
        clips: List[FootageClip],
        audio_path: str,
        script: VideoScript,
        video_format: VideoFormat,
        output_path: str,
    ) -> str:
        spec = FORMAT_SPECS[video_format]
        W, H = spec["width"], spec["height"]

        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        narration = AudioFileClip(audio_path)
        total_duration = narration.duration

        print(f"      ✂️  Montando {len(clips)} clipes...")
        base_clips = self._assemble_video_clips(clips, total_duration, W, H)

        print(f"      📝 Adicionando textos e legendas...")
        overlay_clips = self._create_all_overlays(script, total_duration, W, H, video_format)

        all_layers = base_clips + overlay_clips
        final = CompositeVideoClip(all_layers, size=(W, H))
        final = final.with_audio(narration)
        final = final.with_duration(total_duration)

        # Color grade
        final = final.with_effects([
            vfx.LumContrast(lum=0, contrast=0.05, contrast_threshold=128),
            vfx.MultiplyColor(factor=1.05),
        ])

        print(f"      💾 Renderizando {spec['label']} ({W}x{H})...")
        final.write_videofile(
            output_path,
            fps=spec["fps"],
            codec="libx264",
            audio_codec="aac",
            bitrate="6000k",
            audio_bitrate="192k",
            threads=4,
            preset="fast",
            logger=None,
        )

        narration.close()
        final.close()

        size_mb = os.path.getsize(output_path) / (1024 * 1024)
        print(f"      📦 {spec['label']} pronto: {size_mb:.1f} MB")
        return output_path

    # ─────────────────────────────────────────────────────────────
    # MONTAGEM DE CLIPES
    # ─────────────────────────────────────────────────────────────

    def _assemble_video_clips(
        self, clips: List[FootageClip], total_duration: float, W: int, H: int
    ) -> List:
        if not clips:
            bg = ColorClip(size=(W, H), color=[8, 8, 20], duration=total_duration)
            return [bg]

        result = []
        segment_duration = total_duration / len(clips)
        current_time = 0.0
        clip_idx = 0

        while current_time < total_duration - 0.1:
            clip_data = clips[clip_idx % len(clips)]
            remaining = total_duration - current_time
            seg_dur = min(segment_duration, remaining)
            if seg_dur < 0.5:
                break

            try:
                vc = self._process_clip(clip_data, seg_dur, W, H)
                vc = vc.with_start(current_time)
                result.append(vc)
            except Exception:
                fallback = ColorClip(size=(W, H), color=[12, 12, 25], duration=seg_dur)
                result.append(fallback.with_start(current_time))

            current_time += seg_dur
            clip_idx += 1

        return result

    def _process_clip(self, clip_data: FootageClip, seg_dur: float, W: int, H: int):
        vc = VideoFileClip(clip_data.path, audio=False)

        if vc.duration < seg_dur:
            vc = vc.with_effects([vfx.Loop(duration=seg_dur)])
        else:
            vc = vc.subclipped(0, seg_dur)

        vc = self._resize_and_crop(vc, W, H)
        fade = min(0.35, seg_dur / 4)
        vc = vc.with_effects([vfx.FadeIn(fade), vfx.FadeOut(fade)])
        return vc

    def _resize_and_crop(self, clip, W: int, H: int):
        scale = max(W / clip.w, H / clip.h)
        new_w = int(clip.w * scale)
        new_h = int(clip.h * scale)
        clip = clip.resized((new_w, new_h))
        clip = clip.cropped(
            x_center=new_w // 2, y_center=new_h // 2,
            width=W, height=H,
        )
        return clip

    # ─────────────────────────────────────────────────────────────
    # OVERLAYS DE TEXTO
    # ─────────────────────────────────────────────────────────────

    def _create_all_overlays(
        self, script: VideoScript, total_duration: float,
        W: int, H: int, video_format: VideoFormat,
    ) -> List:
        overlays = []

        # Título (0–3s)
        t = self._make_title_clip(script.title, W, H, duration=3.0)
        if t:
            overlays.append(t.with_start(0))

        # Badge de tendência (3–6s)
        if script.trending_angle:
            badge = self._make_badge_clip(script.trending_angle, W, H, duration=3.0)
            if badge:
                overlays.append(badge.with_start(3.0))

        # Legendas por segmento
        overlays += self._make_caption_clips(script.segments, total_duration, W, H)

        # CTA (últimos 3.5s)
        cta_start = max(0, total_duration - 3.5)
        c = self._make_cta_clip(W, H, video_format, duration=3.5)
        if c:
            overlays.append(c.with_start(cta_start))

        return overlays

    def _make_title_clip(self, title: str, W: int, H: int, duration: float) -> Optional[ImageClip]:
        try:
            img = self._render_title(title, W, H)
            clip = ImageClip(np.array(img), duration=duration)
            return clip.with_effects([vfx.FadeIn(0.4), vfx.FadeOut(0.5)])
        except Exception:
            return None

    def _render_title(self, title: str, W: int, H: int) -> Image.Image:
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        bar_h = int(H * 0.15)
        bar_y = int(H * 0.06)

        for dy in range(bar_h):
            t = dy / bar_h
            alpha = int(190 * (1 - abs(2 * t - 1) ** 1.5))
            draw.rectangle([(0, bar_y + dy), (W, bar_y + dy + 1)], fill=(0, 0, 0, alpha))

        draw.rectangle([(0, bar_y), (W, bar_y + 4)], fill=(*self.COLORS["accent"], 230))

        font_size = max(int(min(W, H) * 0.042), 22)
        font = self._get_font(font_size, bold=True)
        text = title[:65] + ("…" if len(title) > 65 else "")
        wrapped = self._wrap_text(text, font, int(W * 0.84), draw)

        ty = bar_y + int(bar_h * 0.22)
        for dx, dy in [(2, 2), (2, -2), (-2, 2), (-2, -2)]:
            draw.text((W // 2 + dx, ty + dy), wrapped, font=font,
                      fill=(0, 0, 0, 160), anchor="mt", align="center")
        draw.text((W // 2, ty), wrapped, font=font,
                  fill=(255, 255, 255, 255), anchor="mt", align="center")
        return img

    def _make_badge_clip(self, angle: str, W: int, H: int, duration: float) -> Optional[ImageClip]:
        """Badge de 'em alta' com o ângulo de tendência."""
        try:
            img  = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)

            font_size = max(int(min(W, H) * 0.028), 16)
            font = self._get_font(font_size, bold=True)
            text = f"🔥 {angle[:60]}"
            wrapped = self._wrap_text(text, font, int(W * 0.80), draw)

            bbox = draw.textbbox((0, 0), wrapped, font=font, align="center")
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            pad = int(W * 0.02)

            bx = int(W * 0.05)
            by = int(H * 0.22)
            bw = min(tw + pad * 4, int(W * 0.90))
            bh = th + pad * 2

            draw.rounded_rectangle(
                [(bx, by), (bx + bw, by + bh)],
                radius=10, fill=(200, 30, 30, 200),
            )
            draw.text((bx + bw // 2, by + pad), wrapped, font=font,
                      fill=(255, 255, 255, 255), anchor="mt", align="center")

            clip = ImageClip(np.array(img), duration=duration)
            return clip.with_effects([vfx.FadeIn(0.3), vfx.FadeOut(0.4)])
        except Exception:
            return None

    def _make_caption_clips(
        self, segments: List[str], total_duration: float, W: int, H: int
    ) -> List:
        caps = []
        if not segments:
            return caps

        start_offset = 6.5
        end_offset   = 4.0
        available    = total_duration - start_offset - end_offset
        seg_dur      = max(available / len(segments), 1.0)

        for i, seg in enumerate(segments):
            t0 = start_offset + i * seg_dur
            if t0 >= total_duration - end_offset:
                break
            dur = min(seg_dur, total_duration - end_offset - t0)
            if dur < 0.5:
                continue
            try:
                clip = self._make_single_caption(seg, W, H, dur)
                if clip:
                    caps.append(clip.with_start(t0))
            except Exception:
                pass
        return caps

    def _make_single_caption(self, text: str, W: int, H: int, duration: float) -> Optional[ImageClip]:
        try:
            img = self._render_caption(text, W, H)
            clip = ImageClip(np.array(img), duration=duration)
            return clip.with_effects([vfx.FadeIn(0.2), vfx.FadeOut(0.2)])
        except Exception:
            return None

    def _render_caption(self, text: str, W: int, H: int) -> Image.Image:
        img  = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        font_size = max(int(min(W, H) * 0.033), 18)
        font = self._get_font(font_size, bold=False)
        short = text[:120] + ("…" if len(text) > 120 else "")
        wrapped = self._wrap_text(short, font, int(W * 0.88), draw)

        bbox = draw.textbbox((0, 0), wrapped, font=font, align="center")
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        pad = int(W * 0.025)

        bg_w = min(tw + pad * 4, int(W * 0.93))
        bg_h = th + pad * 2
        bx   = (W - bg_w) // 2
        by   = int(H * 0.72)

        draw.rounded_rectangle(
            [(bx, by), (bx + bg_w, by + bg_h)],
            radius=14, fill=(0, 0, 0, 168),
        )
        tx, ty = W // 2, by + pad
        for dx, dy in [(1, 1), (1, -1), (-1, 1), (-1, -1)]:
            draw.text((tx + dx, ty + dy), wrapped, font=font,
                      fill=(0, 0, 0, 140), anchor="mt", align="center")
        draw.text((tx, ty), wrapped, font=font,
                  fill=(255, 255, 255, 255), anchor="mt", align="center")
        return img

    def _make_cta_clip(self, W: int, H: int, fmt: VideoFormat, duration: float) -> Optional[ImageClip]:
        texts = {
            VideoFormat.TIKTOK:    "👆 Siga para mais conteúdo!",
            VideoFormat.INSTAGRAM: "❤️  Curta e salve para depois!",
            VideoFormat.YOUTUBE:   "🔔 Inscreva-se e ative o sino!",
        }
        try:
            text = texts.get(fmt, "👍 Gostou? Deixa o like!")
            img  = self._render_cta(text, W, H)
            clip = ImageClip(np.array(img), duration=duration)
            return clip.with_effects([vfx.FadeIn(0.5)])
        except Exception:
            return None

    def _render_cta(self, text: str, W: int, H: int) -> Image.Image:
        img  = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        font_size = max(int(min(W, H) * 0.040), 20)
        font = self._get_font(font_size, bold=True)

        bar_h = int(H * 0.11)
        bx    = int(W * 0.05)
        by    = int(H * 0.83)
        bw    = int(W * 0.90)

        draw.rounded_rectangle(
            [(bx, by), (bx + bw, by + bar_h)],
            radius=20, fill=(*self.COLORS["accent"], 210),
        )
        draw.text((W // 2, by + bar_h // 2), text, font=font,
                  fill=(255, 255, 255, 255), anchor="mm", align="center")
        return img

    # ─────────────────────────────────────────────────────────────
    # UTILIDADES
    # ─────────────────────────────────────────────────────────────

    def _get_font(self, size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
        key = f"{size}_{bold}"
        if key in self._font_cache:
            return self._font_cache[key]

        candidates = (
            [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                "/System/Library/Fonts/Helvetica.ttc",
                "arialbd.ttf",
            ] if bold else [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                "/System/Library/Fonts/Helvetica.ttc",
                "arial.ttf",
            ]
        )

        font = None
        for path in candidates:
            try:
                font = ImageFont.truetype(path, size)
                break
            except (IOError, OSError):
                continue

        if font is None:
            font = ImageFont.load_default()

        self._font_cache[key] = font
        return font

    def _wrap_text(self, text: str, font, max_width: int, draw: ImageDraw.Draw) -> str:
        words = text.split()
        lines, line = [], []
        for word in words:
            test = " ".join(line + [word])
            if draw.textbbox((0, 0), test, font=font)[2] <= max_width:
                line.append(word)
            else:
                if line:
                    lines.append(" ".join(line))
                line = [word]
        if line:
            lines.append(" ".join(line))
        return "\n".join(lines[:4])
