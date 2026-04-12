"""
Geração de narração usando Edge TTS (Microsoft).
Completamente gratuito, sem API key, vozes de alta qualidade em PT-BR.
"""
import asyncio
import os
from typing import List, Tuple
import edge_tts


# Vozes PT-BR disponíveis com descrições
VOICES_PT_BR = [
    ("pt-BR-FranciscaNeural",  "Francisca",  "Feminina • Natural • Suave"),
    ("pt-BR-AntonioNeural",    "Antonio",    "Masculina • Natural • Profissional"),
    ("pt-BR-BrendaNeural",     "Brenda",     "Feminina • Animada • Jovem"),
    ("pt-BR-DonatoNeural",     "Donato",     "Masculina • Grave • Formal"),
    ("pt-BR-ElzaNeural",       "Elza",       "Feminina • Calma • Madura"),
    ("pt-BR-FabioNeural",      "Fabio",      "Masculina • Casual • Amigável"),
    ("pt-BR-GiovannaNeural",   "Giovanna",   "Feminina • Expressiva • Moderna"),
    ("pt-BR-HumbertoNeural",   "Humberto",   "Masculina • Sério • Notícias"),
    ("pt-BR-JulioNeural",      "Julio",      "Masculina • Jovem • Dinâmico"),
    ("pt-BR-LeilaNeural",      "Leila",      "Feminina • Entusiasmada • Vídeos"),
    ("pt-BR-LeticiaNeural",    "Leticia",    "Feminina • Clara • Articulada"),
    ("pt-BR-ManuelaNeural",    "Manuela",    "Feminina • Calorosa • Confiante"),
]


class VoiceGenerator:
    """Gera narração com Edge TTS — 100% gratuito, sem limites."""

    def list_voices(self) -> List[Tuple[str, str, str]]:
        """Retorna lista de (voice_id, nome, descrição)."""
        return VOICES_PT_BR

    def generate_audio(
        self,
        text: str,
        voice_id: str,
        output_path: str,
        rate: str = "+0%",
        volume: str = "+0%",
    ) -> str:
        """
        Gera arquivo de áudio MP3 a partir do texto.

        Args:
            text: Texto para narrar
            voice_id: ID da voz Edge TTS (ex: pt-BR-FranciscaNeural)
            output_path: Caminho do arquivo de saída
            rate: Velocidade (+10%, -10%, etc.)
            volume: Volume (+0%, +10%, etc.)
        Returns:
            Caminho do arquivo gerado
        """
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        # Limpa o texto para narração
        clean_text = self._clean_text(text)

        asyncio.run(self._async_generate(clean_text, voice_id, output_path, rate, volume))
        return output_path

    async def _async_generate(
        self, text: str, voice: str, path: str, rate: str, volume: str
    ):
        communicate = edge_tts.Communicate(text, voice, rate=rate, volume=volume)
        await communicate.save(path)

    def _clean_text(self, text: str) -> str:
        """Remove caracteres problemáticos para TTS."""
        import re
        # Remove markdown
        text = re.sub(r'\*+', '', text)
        text = re.sub(r'#+\s*', '', text)
        text = re.sub(r'\[.*?\]\(.*?\)', '', text)
        # Remove emojis (Edge TTS lida bem mas por segurança)
        text = re.sub(r'[^\w\s.,!?;:\-àáâãéêíóôõúüçÀÁÂÃÉÊÍÓÔÕÚÜÇ]', ' ', text)
        text = re.sub(r' +', ' ', text).strip()
        return text

    def get_audio_duration(self, path: str) -> float:
        """Retorna duração do áudio em segundos."""
        try:
            from moviepy import AudioFileClip
            clip = AudioFileClip(path)
            duration = clip.duration
            clip.close()
            return duration
        except Exception:
            return 60.0
