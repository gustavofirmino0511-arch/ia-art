"""
Geracao de narracao usando Edge TTS (Microsoft).
Completamente gratuito, sem API key, vozes de alta qualidade em PT-BR.
"""
import asyncio
import os
import re
from typing import List, Tuple
import edge_tts


# Vozes PT-BR disponiveis com descricoes
VOICES_PT_BR = [
    ("pt-BR-FranciscaNeural",  "Francisca",  "Feminina - Natural - Suave"),
    ("pt-BR-AntonioNeural",    "Antonio",    "Masculina - Natural - Profissional"),
    ("pt-BR-BrendaNeural",     "Brenda",     "Feminina - Animada - Jovem"),
    ("pt-BR-DonatoNeural",     "Donato",     "Masculina - Grave - Formal"),
    ("pt-BR-ElzaNeural",       "Elza",       "Feminina - Calma - Madura"),
    ("pt-BR-FabioNeural",      "Fabio",      "Masculina - Casual - Amigavel"),
    ("pt-BR-GiovannaNeural",   "Giovanna",   "Feminina - Expressiva - Moderna"),
    ("pt-BR-HumbertoNeural",   "Humberto",   "Masculina - Serio - Noticias"),
    ("pt-BR-JulioNeural",      "Julio",      "Masculina - Jovem - Dinamico"),
    ("pt-BR-LeilaNeural",      "Leila",      "Feminina - Entusiasmada - Videos"),
    ("pt-BR-LeticiaNeural",    "Leticia",    "Feminina - Clara - Articulada"),
    ("pt-BR-ManuelaNeural",    "Manuela",    "Feminina - Calorosa - Confiante"),
]


class VoiceGenerator:
    """Gera narracao com Edge TTS — 100% gratuito, sem limites."""

    def list_voices(self) -> List[Tuple[str, str, str]]:
        return VOICES_PT_BR

    def generate_audio(
        self,
        text: str,
        voice_id: str,
        output_path: str,
        rate: str = "+0%",
        volume: str = "+0%",
    ) -> str:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        clean_text = self._clean_text(text)
        asyncio.run(self._async_generate(clean_text, voice_id, output_path, rate, volume))
        return output_path

    async def _async_generate(
        self, text: str, voice: str, path: str, rate: str, volume: str
    ):
        communicate = edge_tts.Communicate(text, voice, rate=rate, volume=volume)
        await communicate.save(path)

    def _clean_text(self, text: str) -> str:
        text = re.sub(r'\*+', '', text)
        text = re.sub(r'#+\s*', '', text)
        text = re.sub(r'\[.*?\]\(.*?\)', '', text)
        text = re.sub(r'[^\w\s.,!?;:\-àáâãéêíóôõúüçÀÁÂÃÉÊÍÓÔÕÚÜÇ]', ' ', text)
        text = re.sub(r' +', ' ', text).strip()
        return text

    def get_audio_duration(self, path: str) -> float:
        import subprocess, json
        try:
            result = subprocess.run(
                ["ffprobe", "-v", "quiet", "-print_format", "json",
                 "-show_streams", path],
                capture_output=True, text=True,
            )
            data = json.loads(result.stdout)
            for s in data.get("streams", []):
                if "duration" in s:
                    return float(s["duration"])
        except Exception:
            pass
        return 60.0
