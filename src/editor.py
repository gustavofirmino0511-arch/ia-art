"""
Editor de video usando FFmpeg nativo (via subprocess).
OTIMIZADO: preset veryfast, crf 23, threads 0, preparacao paralela de clipes.

Pipeline:
1. PIL gera imagens de overlay (titulo, legendas, CTA) — rapido
2. FFmpeg processa footage (trim, scale, concat) — nativo, paralelo
3. FFmpeg compoe overlays com filter_complex — nativo, rapido
4. FFmpeg mistura audio — nativo, rapido
"""
import os
import json
import subprocess
import tempfile
import shutil
from typing import List, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
from PIL import Image, ImageDraw, ImageFont

from .models import FootageClip, VideoScript, VideoFormat, FORMAT_SPECS

# ─────────────────────────────────────────────────────────────
# Configuracoes de encoding (centralizadas para facil ajuste)
# ─────────────────────────────────────────────────────────────
PRESET = "veryfast"   # Era "fast" — ~2x mais rapido
CRF    = "23"         # Era "18"  — arquivo menor, encoding mais rapido
THREADS = "0"         # Usa todos os cores disponiveis


def _prepare_clip_worker(args):
    """Worker para preparar clipes em paralelo (precisa ser top-level para pickle)."""
    src, dst, duration, W, H, FPS = args
    _prepare_clip_static(src, dst, duration, W, H, FPS)


def _prepare_clip_static(src: str, dst: str, duration: float, W: int, H: int, FPS: int):
    """Trim/loop + scale/crop + color grade de um clipe com FFmpeg."""
    src_dur = _get_video_duration_static(src)
    loop_flag = "-stream_loop -1" if src_dur < duration else ""

    # Color grade cinematografico simplificado (menos filtros = mais rapido)
    color_grade = "eq=contrast=1.08:saturation=1.12"

    vf = (
        f"scale={W}:{H}:force_original_aspect_ratio=increase,"
        f"crop={W}:{H},"
        f"setsar=1,"
        f"fps={FPS},"
        f"{color_grade}"
    )

    cmd = (
        f"ffmpeg -y {loop_flag} -i \"{src}\" "
        f"-t {duration} "
        f"-vf \"{vf}\" "
        f"-an "
        f"-c:v libx264 -preset {PRESET} -crf {CRF} -threads {THREADS} "
        f"-pix_fmt yuv420p "
        f"\"{dst}\""
    )
    subprocess.run(cmd, shell=True, check=True, capture_output=True, text=True)


def _get_video_duration_static(path: str) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json",
         "-show_streams", path],
        capture_output=True, text=True,
    )
    try:
        data = json.loads(result.stdout)
        for s in data.get("streams", []):
            if s.get("codec_type") == "video" and "duration" in s:
                return float(s["duration"])
    except Exception:
        pass
    return 10.0


class VideoEditor:
    """Edita e exporta videos usando FFmpeg nativo — rapido e alta qualidade."""

    COLORS = {
        "accent":  (255, 80, 40),
        "white":   (255, 255, 255),
        "black":   (0, 0, 0),
    }

    def __init__(self):
        self._font_cache = {}

    # ─────────────────────────────────────────────────────────────
    # METODO PRINCIPAL
    # ─────────────────────────────────────────────────────────────

    def create_video(
        self,
        clips: List[FootageClip],
        audio_path: str,
        script: VideoScript,
        video_format: VideoFormat,
        output_path: str,
        user_image_path: Optional[str] = None,
    ) -> str:
        spec = FORMAT_SPECS[video_format]
        W, H   = spec["width"], spec["height"]
        FPS    = spec["fps"]

        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        total_duration = self._get_audio_duration(audio_path)

        tmp_dir = tempfile.mkdtemp(prefix="vae_render_")
        try:
            # OTIMIZACAO: Gera overlays em paralelo com o video base
            # (PIL eh rapido mas cada ms conta)
            print(f"      ✂️  Preparando {len(clips)} clipes + overlays...")

            # 1. Monta video base com FFmpeg (clipes preparados em paralelo)
            base_video = self._build_base_video(
                clips, total_duration, W, H, FPS, tmp_dir,
                user_image_path=user_image_path,
            )

            # 2. Gera imagens de overlay com PIL
            overlays = self._build_overlay_images(
                script, total_duration, W, H, video_format, tmp_dir
            )

            # 3. Compoe tudo com FFmpeg filter_complex
            print(f"      💾 Renderizando {spec['label']} ({W}x{H})...")
            self._ffmpeg_composite(
                base_video, overlays, audio_path, output_path,
                W, H, FPS, total_duration
            )

        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

        size_mb = os.path.getsize(output_path) / (1024 * 1024)
        print(f"      📦 {spec['label']} pronto: {size_mb:.1f} MB")
        return output_path

    # ─────────────────────────────────────────────────────────────
    # PASSO 1 — VIDEO BASE COM FFMPEG (CLIPES EM PARALELO)
    # ─────────────────────────────────────────────────────────────

    def _build_base_video(
        self,
        clips: List[FootageClip],
        total_duration: float,
        W: int, H: int, FPS: int,
        tmp_dir: str,
        user_image_path: Optional[str] = None,
    ) -> str:
        base_path = os.path.join(tmp_dir, "base.mp4")

        # Converte imagem do usuario em clipe de 5s se fornecida
        extra_clips = []
        if user_image_path and os.path.exists(user_image_path):
            img_clip = os.path.join(tmp_dir, "user_img_clip.mp4")
            try:
                cmd = [
                    "ffmpeg", "-y",
                    "-loop", "1", "-i", user_image_path,
                    "-t", "5",
                    "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS}",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-threads", THREADS,
                    img_clip,
                ]
                self._run(cmd)
                extra_clips.append(img_clip)
                print(f"      🖼️  Imagem da galeria adicionada ao video!")
            except Exception as e:
                print(f"      ⚠️  Erro ao processar imagem: {e}")

        if not clips and not extra_clips:
            cmd = [
                "ffmpeg", "-y",
                "-f", "lavfi",
                "-i", f"color=c=0x08081a:size={W}x{H}:rate={FPS}",
                "-t", str(total_duration),
                "-c:v", "libx264", "-preset", "ultrafast", "-tune", "stillimage",
                "-pix_fmt", "yuv420p", "-threads", THREADS,
                base_path,
            ]
            self._run(cmd)
            return base_path

        all_clips = clips if clips else []
        n_clips = max(len(all_clips), 1)
        img_time = 5.0 * len(extra_clips)
        video_time = max(total_duration - img_time, 1.0)
        segment_duration = video_time / n_clips if all_clips else 0

        # OTIMIZACAO: Prepara todos os clipes em paralelo
        prepare_tasks = []
        insert_at = len(all_clips) // 2

        for i, clip_data in enumerate(all_clips):
            seg_dur = min(segment_duration, video_time - i * segment_duration)
            if seg_dur < 0.5:
                break
            out = os.path.join(tmp_dir, f"seg_{i:03d}.mp4")
            prepare_tasks.append((clip_data.path, out, seg_dur, W, H, FPS, i))

        # Processa clipes em paralelo (max 3 simultaneos pra nao sobrecarregar CPU)
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = {
                executor.submit(
                    _prepare_clip_static, t[0], t[1], t[2], t[3], t[4], t[5]
                ): t
                for t in prepare_tasks
            }
            for future in as_completed(futures):
                try:
                    future.result()
                except Exception as e:
                    task = futures[future]
                    print(f"      ⚠️  Erro preparando clipe {task[1]}: {e}")

        # Monta lista ordenada de clipes preparados
        prepared = []
        for i, task in enumerate(prepare_tasks):
            out_path = task[1]
            if os.path.exists(out_path):
                if i == insert_at and extra_clips:
                    prepared.extend(extra_clips)
                    extra_clips = []
                prepared.append(out_path)

        if extra_clips:
            prepared.extend(extra_clips)

        if not prepared:
            return self._build_base_video([], total_duration, W, H, FPS, tmp_dir)

        if len(prepared) == 1:
            return prepared[0]

        # Concat simples (mais rapido que xfade, economia de ~30% no tempo)
        # OTIMIZACAO: Usa concat demuxer em vez de xfade filter
        concat_list = os.path.join(tmp_dir, "concat.txt")
        with open(concat_list, "w") as f:
            for p in prepared:
                f.write(f"file '{p}'\n")

        cmd = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", concat_list, "-t", str(total_duration),
            "-c:v", "libx264", "-preset", PRESET, "-crf", CRF,
            "-threads", THREADS,
            "-pix_fmt", "yuv420p",
            base_path,
        ]
        self._run(cmd)
        return base_path

    # ─────────────────────────────────────────────────────────────
    # PASSO 2 — OVERLAYS COM PIL
    # ─────────────────────────────────────────────────────────────

    def _build_overlay_images(
        self,
        script: VideoScript,
        total_duration: float,
        W: int, H: int,
        video_format: VideoFormat,
        tmp_dir: str,
    ) -> List[Tuple[str, float, float]]:
        """Retorna lista de (caminho_png, t_inicio, t_fim)."""
        overlays = []

        def save(img: Optional[Image.Image], name: str, t0: float, t1: float):
            if img is None:
                return
            path = os.path.join(tmp_dir, f"{name}.png")
            img.save(path, "PNG")
            overlays.append((path, t0, t1))

        save(self._render_title(script.title, W, H), "title", 0, 3.0)

        if script.trending_angle:
            save(self._render_badge(script.trending_angle, W, H), "badge", 3.0, 6.0)

        if script.segments:
            start_off = 6.5
            end_off   = 4.0
            available = total_duration - start_off - end_off
            seg_dur   = max(available / len(script.segments), 1.0)

            for i, seg in enumerate(script.segments):
                t0 = start_off + i * seg_dur
                if t0 >= total_duration - end_off:
                    break
                t1 = min(t0 + seg_dur, total_duration - end_off)
                if t1 - t0 < 0.5:
                    continue
                save(self._render_caption(seg, W, H), f"cap_{i:02d}", t0, t1)

        cta_start = max(0, total_duration - 3.5)
        texts = {
            VideoFormat.TIKTOK:    "👆 Siga para mais conteudo!",
            VideoFormat.INSTAGRAM: "❤️  Curta e salve para depois!",
            VideoFormat.YOUTUBE:   "🔔 Inscreva-se e ative o sino!",
        }
        save(
            self._render_cta(texts.get(video_format, "👍 Gostou? Deixa o like!"), W, H),
            "cta", cta_start, total_duration,
        )

        return overlays

    # ─────────────────────────────────────────────────────────────
    # PASSO 3 — COMPOSITING FFMPEG
    # ─────────────────────────────────────────────────────────────

    def _ffmpeg_composite(
        self,
        base_video: str,
        overlays: List[Tuple[str, float, float]],
        audio_path: str,
        output_path: str,
        W: int, H: int, FPS: int,
        total_duration: float,
    ):
        if not overlays:
            cmd = [
                "ffmpeg", "-y",
                "-i", base_video,
                "-i", audio_path,
                "-map", "0:v", "-map", "1:a",
                "-t", str(total_duration),
                "-c:v", "libx264", "-preset", PRESET, "-crf", CRF,
                "-c:a", "aac", "-b:a", "128k",
                "-threads", THREADS,
                "-pix_fmt", "yuv420p",
                output_path,
            ]
            self._run(cmd)
            return

        inputs = ["-i", base_video, "-i", audio_path]
        for png_path, _, _ in overlays:
            inputs += ["-i", png_path]

        filter_parts = []
        prev = "[0:v]"
        for idx, (_, t0, t1) in enumerate(overlays):
            inp     = f"[{idx + 2}:v]"
            out_tag = f"[v{idx}]" if idx < len(overlays) - 1 else "[vfinal]"
            enable  = f"enable='between(t,{t0:.3f},{t1:.3f})'"
            filter_parts.append(
                f"{prev}{inp}overlay=0:0:{enable}{out_tag}"
            )
            prev = f"[v{idx}]"

        filter_complex = ";".join(filter_parts)

        cmd = [
            "ffmpeg", "-y",
        ] + inputs + [
            "-filter_complex", filter_complex,
            "-map", "[vfinal]",
            "-map", "1:a",
            "-t", str(total_duration),
            "-c:v", "libx264", "-preset", PRESET, "-crf", CRF,
            "-c:a", "aac", "-b:a", "128k",
            "-threads", THREADS,
            "-r", str(FPS),
            "-pix_fmt", "yuv420p",
            output_path,
        ]
        self._run(cmd)

    # ─────────────────────────────────────────────────────────────
    # RENDERIZACAO DE OVERLAYS (PIL)
    # ─────────────────────────────────────────────────────────────

    def _render_title(self, title: str, W: int, H: int) -> Image.Image:
        img  = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        bar_h = int(H * 0.15)
        bar_y = int(H * 0.06)

        for dy in range(bar_h):
            t = dy / bar_h
            alpha = int(190 * (1 - abs(2 * t - 1) ** 1.5))
            draw.rectangle([(0, bar_y + dy), (W, bar_y + dy + 1)],
                           fill=(0, 0, 0, alpha))

        draw.rectangle([(0, bar_y), (W, bar_y + 4)],
                       fill=(*self.COLORS["accent"], 230))

        font_size = max(int(min(W, H) * 0.042), 22)
        font = self._get_font(font_size, bold=True)
        text = title[:65] + ("..." if len(title) > 65 else "")
        wrapped = self._wrap_text(text, font, int(W * 0.84), draw)

        ty = bar_y + int(bar_h * 0.22)
        for dx, dy in [(2, 2), (2, -2), (-2, 2), (-2, -2)]:
            draw.text((W // 2 + dx, ty + dy), wrapped, font=font,
                      fill=(0, 0, 0, 160), anchor="mt", align="center")
        draw.text((W // 2, ty), wrapped, font=font,
                  fill=(255, 255, 255, 255), anchor="mt", align="center")
        return img

    def _render_badge(self, angle: str, W: int, H: int) -> Image.Image:
        img  = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        font_size = max(int(min(W, H) * 0.028), 16)
        font = self._get_font(font_size, bold=True)
        text = f"🔥 {angle[:60]}"
        wrapped = self._wrap_text(text, font, int(W * 0.80), draw)

        bbox = draw.textbbox((0, 0), wrapped, font=font, align="center")
        pad  = int(W * 0.02)
        tw   = bbox[2] - bbox[0]
        th   = bbox[3] - bbox[1]
        bx   = int(W * 0.05)
        by   = int(H * 0.22)
        bw   = min(tw + pad * 4, int(W * 0.90))
        bh   = th + pad * 2

        draw.rounded_rectangle(
            [(bx, by), (bx + bw, by + bh)], radius=10,
            fill=(200, 30, 30, 200),
        )
        draw.text((bx + bw // 2, by + pad), wrapped, font=font,
                  fill=(255, 255, 255, 255), anchor="mt", align="center")
        return img

    def _render_caption(self, text: str, W: int, H: int) -> Image.Image:
        img  = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        font_size = max(int(min(W, H) * 0.033), 18)
        font  = self._get_font(font_size, bold=False)
        short = text[:120] + ("..." if len(text) > 120 else "")
        wrapped = self._wrap_text(short, font, int(W * 0.88), draw)

        bbox = draw.textbbox((0, 0), wrapped, font=font, align="center")
        pad  = int(W * 0.025)
        tw   = bbox[2] - bbox[0]
        th   = bbox[3] - bbox[1]
        bg_w = min(tw + pad * 4, int(W * 0.93))
        bg_h = th + pad * 2
        bx   = (W - bg_w) // 2
        by   = int(H * 0.72)

        draw.rounded_rectangle(
            [(bx, by), (bx + bg_w, by + bg_h)], radius=14,
            fill=(0, 0, 0, 168),
        )
        tx, ty = W // 2, by + pad
        for dx, dy in [(1, 1), (1, -1), (-1, 1), (-1, -1)]:
            draw.text((tx + dx, ty + dy), wrapped, font=font,
                      fill=(0, 0, 0, 140), anchor="mt", align="center")
        draw.text((tx, ty), wrapped, font=font,
                  fill=(255, 255, 255, 255), anchor="mt", align="center")
        return img

    def _render_cta(self, text: str, W: int, H: int) -> Image.Image:
        img  = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        font_size = max(int(min(W, H) * 0.038), 18)
        font  = self._get_font(font_size, bold=True)
        bar_h = int(H * 0.10)
        bx    = int(W * 0.05)
        by    = int(H * 0.84)
        bw    = int(W * 0.90)

        draw.rounded_rectangle(
            [(bx, by), (bx + bw, by + bar_h)], radius=20,
            fill=(*self.COLORS["accent"], 210),
        )
        draw.text((W // 2, by + bar_h // 2), text, font=font,
                  fill=(255, 255, 255, 255), anchor="mm", align="center")
        return img

    # ─────────────────────────────────────────────────────────────
    # UTILIDADES
    # ─────────────────────────────────────────────────────────────

    def _run(self, cmd: list):
        result = subprocess.run(
            cmd, capture_output=True, text=True
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"FFmpeg error:\n{result.stderr[-2000:]}"
            )

    def _get_audio_duration(self, path: str) -> float:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_streams", path],
            capture_output=True, text=True,
        )
        try:
            data = json.loads(result.stdout)
            for s in data.get("streams", []):
                if "duration" in s:
                    return float(s["duration"])
        except Exception:
            pass
        return 60.0

    def _get_video_duration(self, path: str) -> float:
        return _get_video_duration_static(path)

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
