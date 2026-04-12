"""
Video AI Creator — Interface Web com Gradio
Acessível pelo celular via Hugging Face Spaces.
"""
import os
import json
import time
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

import gradio as gr

from src.models import VideoFormat, FORMAT_SPECS
from src.research import TrendingResearcher
from src.script_gen import ScriptGenerator
from src.voice_gen import VoiceGenerator, VOICES_PT_BR
from src.footage import FootageFetcher
from src.editor import VideoEditor


# ─────────────────────────────────────────────────────────────
# CARREGA API KEYS (Hugging Face Secrets ou .env)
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
# PIPELINE PRINCIPAL
# ─────────────────────────────────────────────────────────────

def generate_video(
    topic: str,
    duration: int,
    voice_choice: str,
    speed_choice: str,
    format_choice: str,
    progress=gr.Progress(),
) -> tuple:
    """
    Pipeline completo:
    1. Pesquisa tendências (DuckDuckGo + Groq)
    2. Gera roteiro (Groq + Gemini)
    3. Gera narração (Edge TTS)
    4. Baixa footage (Pexels)
    5. Edita e exporta o vídeo
    """

    if not topic.strip():
        raise gr.Error("Digite um tema para o vídeo!")

    missing = []
    if not GROQ_API_KEY:   missing.append("GROQ_API_KEY")
    if not GEMINI_API_KEY: missing.append("GEMINI_API_KEY")
    if not PEXELS_API_KEY: missing.append("PEXELS_API_KEY")
    if missing:
        raise gr.Error(f"API keys faltando: {', '.join(missing)}")

    # Diretório temporário para este job
    job_dir = tempfile.mkdtemp(prefix="videoai_")
    footage_dir = os.path.join(job_dir, "footage")
    os.makedirs(footage_dir, exist_ok=True)

    # Mapeia choices de interface
    voice_id = voice_choice.split(" | ")[0].strip()
    speed_map = {"Lenta": "-10%", "Normal": "+0%", "Rápida": "+12%"}
    rate = speed_map.get(speed_choice, "+0%")

    fmt_map = {
        "TikTok (9:16)":    VideoFormat.TIKTOK,
        "Instagram (1:1)":  VideoFormat.INSTAGRAM,
        "YouTube (16:9)":   VideoFormat.YOUTUBE,
    }
    video_format = fmt_map.get(format_choice, VideoFormat.TIKTOK)

    log_lines = []

    def log(msg: str):
        log_lines.append(msg)
        return "\n".join(log_lines)

    try:
        # ── 1. Pesquisa de tendências ──────────────────────────
        progress(0.05, desc="🔍 Pesquisando tendências...")
        researcher  = TrendingResearcher(GROQ_API_KEY)
        trending    = researcher.research(topic)
        status_text = log(f"✅ Tendência identificada: {trending.trending_angle}")
        yield None, status_text

        # ── 2. Gerar roteiro ──────────────────────────────────
        progress(0.20, desc="🤖 Gerando roteiro com Groq + Gemini...")
        script_gen = ScriptGenerator(GROQ_API_KEY, GEMINI_API_KEY)
        script     = script_gen.generate(topic, trending, duration=int(duration))
        status_text = log(f"✅ Roteiro criado: \"{script.title}\"")
        yield None, status_text

        # ── 3. Narração ────────────────────────────────────────
        progress(0.35, desc="🎙️ Gerando narração com Edge TTS...")
        audio_path  = os.path.join(job_dir, "narration.mp3")
        voice_gen   = VoiceGenerator()
        voice_gen.generate_audio(
            text=script.narration,
            voice_id=voice_id,
            output_path=audio_path,
            rate=rate,
        )
        status_text = log("✅ Narração gerada!")
        yield None, status_text

        # ── 4. Footage ─────────────────────────────────────────
        progress(0.50, desc="🎬 Buscando footage no Pexels...")
        fetcher = FootageFetcher(PEXELS_API_KEY)
        clips   = fetcher.fetch_clips(
            queries=script.search_queries,
            total_duration=float(script.estimated_duration),
            output_dir=footage_dir,
        )
        status_text = log(f"✅ {len(clips)} clipes baixados")
        yield None, status_text

        # ── 5. Editar e exportar ───────────────────────────────
        progress(0.65, desc="✂️ Editando e renderizando...")
        editor      = VideoEditor()
        output_path = os.path.join(job_dir, "video.mp4")

        editor.create_video(
            clips=clips,
            audio_path=audio_path,
            script=script,
            video_format=video_format,
            output_path=output_path,
        )

        size_mb = os.path.getsize(output_path) / (1024 * 1024)
        status_text = log(f"✅ Vídeo renderizado! ({size_mb:.1f} MB)")
        yield None, status_text

        # ── 6. Salva metadados ─────────────────────────────────
        progress(0.95, desc="📊 Salvando metadados...")
        _save_metadata(script, job_dir, script_gen)

        # ── Resultado final ────────────────────────────────────
        progress(1.0, desc="🎉 Pronto!")

        try:
            descriptions = json.loads(script.description)
        except Exception:
            descriptions = {}

        platform_key = format_choice.split(" ")[0].lower()
        desc_out = descriptions.get(platform_key, script.description[:200])
        tags_out = " ".join(script_gen.get_platform_tags(script, platform_key))

        final_log = log(
            f"\n🎬 VÍDEO PRONTO!\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"📌 Título: {script.title}\n"
            f"🔥 Tendência: {trending.trending_angle}\n"
            f"⏱️ Duração: ~{script.estimated_duration}s\n"
            f"📝 Descrição: {desc_out}\n"
            f"🏷️ Tags: {tags_out}"
        )

        yield output_path, final_log

    except Exception as e:
        error_msg = log(f"❌ Erro: {str(e)}")
        yield None, error_msg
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

VOICE_OPTIONS = [
    f"{v[0]} | {v[1]} — {v[2]}" for v in VOICES_PT_BR
]

FORMAT_OPTIONS = ["TikTok (9:16)", "Instagram (1:1)", "YouTube (16:9)"]

CSS = """
.container { max-width: 800px; margin: auto; }
.title { text-align: center; font-size: 2em; margin-bottom: 0.2em; }
.subtitle { text-align: center; color: #666; margin-bottom: 1.5em; }
.generate-btn { background: linear-gradient(135deg, #ff5028, #ff8c42) !important; color: white !important; font-size: 1.1em !important; padding: 12px !important; }
"""

with gr.Blocks(css=CSS, title="🎬 Video AI Creator", theme=gr.themes.Soft()) as demo:

    gr.HTML("""
        <div class="title">🎬 Video AI Creator</div>
        <div class="subtitle">
            Cria vídeos profissionais com IA • Pesquisa tendências automaticamente<br>
            <small>Powered by Groq • Gemini • Edge TTS • Pexels</small>
        </div>
    """)

    with gr.Row():
        with gr.Column(scale=2):

            topic_input = gr.Textbox(
                label="🎯 Tema do vídeo",
                placeholder="Ex: nutrição, academia, dinheiro, tecnologia...",
                lines=2,
            )

            with gr.Row():
                duration_slider = gr.Slider(
                    minimum=15, maximum=90, value=45, step=5,
                    label="⏱️ Duração (segundos)",
                )
                format_radio = gr.Radio(
                    choices=FORMAT_OPTIONS,
                    value="TikTok (9:16)",
                    label="📱 Formato",
                )

            voice_dropdown = gr.Dropdown(
                choices=VOICE_OPTIONS,
                value=VOICE_OPTIONS[0],
                label="🎙️ Voz de narração",
            )

            speed_radio = gr.Radio(
                choices=["Lenta", "Normal", "Rápida"],
                value="Normal",
                label="🎚️ Velocidade da narração",
            )

            generate_btn = gr.Button(
                "🚀 Gerar Vídeo",
                variant="primary",
                elem_classes=["generate-btn"],
            )

        with gr.Column(scale=2):
            video_output = gr.Video(
                label="🎬 Vídeo Gerado",
                height=400,
            )
            status_output = gr.Textbox(
                label="📋 Status",
                lines=12,
                interactive=False,
            )

    gr.HTML("""
        <div style="text-align:center; margin-top:1em; color:#888; font-size:0.85em;">
            ⚡ Groq (Llama 3.3 70B) + Gemini 1.5 Flash + Edge TTS + Pexels • 100% Gratuito
        </div>
    """)

    generate_btn.click(
        fn=generate_video,
        inputs=[topic_input, duration_slider, voice_dropdown, speed_radio, format_radio],
        outputs=[video_output, status_output],
    )


if __name__ == "__main__":
    demo.launch(share=False)
