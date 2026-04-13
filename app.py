"""
Video AI Creator — Interface Web com Gradio
OTIMIZADO: Pipeline paralelo (narracao + footage simultaneos), tempo estimado reduzido.
"""
import os
import json
import shutil
import tempfile
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

import gradio as gr

from src.models import VideoFormat, FORMAT_SPECS
from src.research import TrendingResearcher
from src.script_gen import ScriptGenerator
from src.voice_gen import VoiceGenerator, VOICES_PT_BR
from src.footage import FootageFetcher
from src.editor import VideoEditor


# ─────────────────────────────────────────────────────────────
# CARREGA API KEYS
# ─────────────────────────────────────────────────────────────

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

GROQ_API_KEY   = os.getenv("GROQ_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")


# ─────────────────────────────────────────────────────────────
# TEMPO ESTIMADO (reduzido com otimizacoes)
# ─────────────────────────────────────────────────────────────

def estimate_time(duration: int) -> str:
    """Estima quanto tempo vai demorar para gerar o video."""
    # ~3x o tempo do video (era 5x antes das otimizacoes)
    secs = int(duration * 3)
    if secs < 60:
        return f"~{secs} segundos"
    mins = secs // 60
    rem  = secs % 60
    if rem == 0:
        return f"~{mins} minuto{'s' if mins > 1 else ''}"
    return f"~{mins}min {rem}s"


# ─────────────────────────────────────────────────────────────
# PIPELINE PRINCIPAL (OTIMIZADO)
# ─────────────────────────────────────────────────────────────

def generate_video(
    topic: str,
    duration: int,
    voice_choice: str,
    speed_choice: str,
    format_choice: str,
    user_image,
    progress=gr.Progress(),
) -> tuple:

    if not topic.strip():
        raise gr.Error("Digite um tema para o video!")

    missing = []
    if not GROQ_API_KEY:   missing.append("GROQ_API_KEY")
    if not GEMINI_API_KEY: missing.append("GEMINI_API_KEY")
    if not PEXELS_API_KEY: missing.append("PEXELS_API_KEY")
    if missing:
        raise gr.Error(f"API keys faltando: {', '.join(missing)}")

    job_dir = tempfile.mkdtemp(prefix="videoai_")
    footage_dir = os.path.join(job_dir, "footage")
    os.makedirs(footage_dir, exist_ok=True)

    voice_id  = voice_choice.split(" | ")[0].strip()
    speed_map = {"Lenta": "-10%", "Normal": "+0%", "Rapida": "+12%"}
    rate      = speed_map.get(speed_choice, "+0%")

    fmt_map = {
        "TikTok (9:16)":   VideoFormat.TIKTOK,
        "Instagram (1:1)": VideoFormat.INSTAGRAM,
        "YouTube (16:9)":  VideoFormat.YOUTUBE,
    }
    video_format = fmt_map.get(format_choice, VideoFormat.TIKTOK)

    log_lines = []
    def log(msg: str):
        log_lines.append(msg)
        return "\n".join(log_lines)

    est = estimate_time(int(duration))

    try:
        # ── 1. Pesquisa tendencias (queries paralelas internamente) ──
        progress(0.05, desc="🔍 Pesquisando tendencias...")
        status_text = log(f"⏳ Tempo estimado: {est}\n")
        yield None, None, status_text

        researcher = TrendingResearcher(GROQ_API_KEY)
        trending   = researcher.research(topic)
        status_text = log(f"✅ Tendencia: {trending.trending_angle}")
        yield None, None, status_text

        # ── 2. Roteiro ──────────────────────────────────────────
        progress(0.20, desc="🤖 Gerando roteiro...")
        script_gen = ScriptGenerator(GROQ_API_KEY, GEMINI_API_KEY)
        script     = script_gen.generate(topic, trending, duration=int(duration))
        status_text = log(f"✅ Roteiro: \"{script.title}\"")
        yield None, None, status_text

        # ── 3. OTIMIZACAO: Narracao + Footage em PARALELO ───────
        # Sao independentes: narracao depende do script, footage depende das queries
        progress(0.35, desc="🎙️🎬 Narracao + clipes em paralelo...")
        audio_path = os.path.join(job_dir, "narration.mp3")

        clips = []
        audio_error = None
        clips_error = None

        def gen_audio():
            nonlocal audio_error
            try:
                VoiceGenerator().generate_audio(
                    text=script.narration,
                    voice_id=voice_id,
                    output_path=audio_path,
                    rate=rate,
                )
            except Exception as e:
                audio_error = e

        def fetch_footage():
            nonlocal clips, clips_error
            try:
                clips = FootageFetcher(PEXELS_API_KEY).fetch_clips(
                    queries=script.search_queries,
                    total_duration=float(script.estimated_duration),
                    output_dir=footage_dir,
                )
            except Exception as e:
                clips_error = e

        # Executa ambos em paralelo
        with ThreadPoolExecutor(max_workers=2) as executor:
            fut_audio = executor.submit(gen_audio)
            fut_clips = executor.submit(fetch_footage)
            fut_audio.result()
            fut_clips.result()

        if audio_error:
            raise audio_error
        if clips_error:
            raise clips_error

        status_text = log(f"✅ Narracao gerada + {len(clips)} clipes baixados")
        yield None, None, status_text

        # ── 4. Salva imagem do usuario como clipe extra ──────────
        user_image_path = None
        if user_image is not None:
            try:
                from PIL import Image as PILImage
                import numpy as np
                img_path = os.path.join(job_dir, "user_image.jpg")
                if isinstance(user_image, np.ndarray):
                    PILImage.fromarray(user_image).save(img_path)
                else:
                    shutil.copy(str(user_image), img_path)
                user_image_path = img_path
                status_text = log("✅ Imagem da galeria adicionada!")
                yield None, None, status_text
            except Exception as e:
                status_text = log(f"⚠️ Imagem ignorada: {e}")
                yield None, None, status_text

        # ── 5. Renderiza (clipes preparados em paralelo internamente) ──
        progress(0.65, desc="✂️ Renderizando video...")
        output_path = os.path.join(job_dir, "video.mp4")
        VideoEditor().create_video(
            clips=clips,
            audio_path=audio_path,
            script=script,
            video_format=video_format,
            output_path=output_path,
            user_image_path=user_image_path,
        )

        size_mb = os.path.getsize(output_path) / (1024 * 1024)
        status_text = log(f"✅ Video pronto! ({size_mb:.1f} MB)")
        yield None, None, status_text

        # ── 6. Metadados ────────────────────────────────────────
        progress(0.95, desc="📊 Finalizando...")
        _save_metadata(script, job_dir, script_gen)

        progress(1.0, desc="🎉 Pronto!")

        try:
            descriptions = json.loads(script.description)
        except Exception:
            descriptions = {}

        platform_key = format_choice.split(" ")[0].lower()
        desc_out = descriptions.get(platform_key, "")
        tags_out = " ".join(script_gen.get_platform_tags(script, platform_key))

        final_log = log(
            f"\n🎬 VIDEO PRONTO!\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"📌 {script.title}\n"
            f"🔥 {trending.trending_angle}\n"
            f"⏱️ ~{script.estimated_duration}s\n"
            f"📝 {desc_out}\n"
            f"🏷️ {tags_out}"
        )

        yield output_path, output_path, final_log

    except Exception as e:
        yield None, None, log(f"❌ Erro: {str(e)}")
        raise gr.Error(str(e))


def _save_metadata(script, output_dir: str, script_gen):
    try:
        descriptions = json.loads(script.description)
    except Exception:
        descriptions = {}
    metadata = {
        "generated_at": datetime.now().isoformat(),
        "title": script.title,
        "trending_angle": script.trending_angle,
        "narration": script.narration,
        "estimated_duration_seconds": script.estimated_duration,
        "platforms": {
            "tiktok":    {"description": descriptions.get("tiktok", ""),    "hashtags": script_gen.get_platform_tags(script, "tiktok")},
            "instagram": {"description": descriptions.get("instagram", ""), "hashtags": script_gen.get_platform_tags(script, "instagram")},
            "youtube":   {"description": descriptions.get("youtube", ""),   "tags":     script_gen.get_platform_tags(script, "youtube")},
        },
        "all_tags": script.tags,
        "segments": script.segments,
    }
    with open(os.path.join(output_dir, "metadata.json"), "w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)


# ─────────────────────────────────────────────────────────────
# INTERFACE GRADIO
# ─────────────────────────────────────────────────────────────

VOICE_OPTIONS  = [f"{v[0]} | {v[1]} — {v[2]}" for v in VOICES_PT_BR]
FORMAT_OPTIONS = ["TikTok (9:16)", "Instagram (1:1)", "YouTube (16:9)"]

CSS = """
.generate-btn {
    background: linear-gradient(135deg, #ff5028, #ff8c42) !important;
    color: white !important;
    font-size: 1.1em !important;
    padding: 14px !important;
    width: 100% !important;
}
.download-btn {
    background: linear-gradient(135deg, #1a9e5c, #27c97a) !important;
    color: white !important;
    font-size: 1em !important;
    padding: 12px !important;
    width: 100% !important;
}
.est-time {
    text-align: center;
    font-size: 0.85em;
    color: #aaa;
    margin-top: -8px;
    margin-bottom: 4px;
}
"""

with gr.Blocks(title="🎬 Video AI Creator", theme=gr.themes.Soft(), css=CSS) as demo:

    gr.HTML("""
        <div style="text-align:center; padding:12px 0 4px 0;">
            <div style="font-size:1.8em; font-weight:bold;">🎬 Video AI Creator</div>
            <div style="color:#888; font-size:0.9em; margin-top:4px;">
                Cria videos com IA - Pesquisa tendencias automaticamente
            </div>
        </div>
    """)

    topic_input = gr.Textbox(
        label="🎯 Tema do video",
        placeholder="Ex: nutricao, academia, dinheiro, tecnologia...",
        lines=2,
    )

    duration_slider = gr.Slider(
        minimum=15, maximum=600, value=45, step=5,
        label="⏱️ Duracao em segundos (15s ate 10 min)",
    )

    est_time_display = gr.HTML(
        value=f'<div class="est-time">⏳ Tempo estimado de geracao: {estimate_time(45)}</div>'
    )

    def update_estimate(duration):
        return f'<div class="est-time">⏳ Tempo estimado de geracao: {estimate_time(int(duration))}</div>'

    duration_slider.change(fn=update_estimate, inputs=duration_slider, outputs=est_time_display)

    format_radio = gr.Radio(
        choices=FORMAT_OPTIONS,
        value="TikTok (9:16)",
        label="📱 Formato do video",
    )

    voice_dropdown = gr.Dropdown(
        choices=VOICE_OPTIONS,
        value=VOICE_OPTIONS[0],
        label="🎙️ Voz de narracao",
    )

    speed_radio = gr.Radio(
        choices=["Lenta", "Normal", "Rapida"],
        value="Normal",
        label="🎚️ Velocidade da narracao",
    )

    user_image_input = gr.Image(
        label="🖼️ Adicionar imagem da galeria (opcional)",
        type="numpy",
        sources=["upload"],
    )

    generate_btn = gr.Button(
        "🚀 Gerar Video",
        variant="primary",
        elem_classes=["generate-btn"],
    )

    status_output = gr.Textbox(
        label="📋 Status",
        lines=8,
        interactive=False,
    )

    video_output = gr.Video(
        label="🎬 Video Gerado",
    )

    download_btn = gr.DownloadButton(
        label="⬇️ Salvar video na galeria",
        elem_classes=["download-btn"],
        visible=False,
    )

    gr.HTML("""
        <div style="text-align:center; margin-top:8px; color:#888; font-size:0.8em;">
            ⚡ Groq + Gemini + Edge TTS + Pexels + FFmpeg — 100% Gratuito | ⚡ Pipeline Otimizado
        </div>
    """)

    def on_generate(topic, duration, voice, speed, fmt, image, progress=gr.Progress()):
        for video_path, dl_path, status in generate_video(
            topic, duration, voice, speed, fmt, image, progress
        ):
            visible = dl_path is not None
            yield (
                video_path,
                gr.update(value=dl_path, visible=visible),
                status,
            )

    generate_btn.click(
        fn=on_generate,
        inputs=[topic_input, duration_slider, voice_dropdown,
                speed_radio, format_radio, user_image_input],
        outputs=[video_output, download_btn, status_output],
    )


if __name__ == "__main__":
    demo.launch(share=False)
