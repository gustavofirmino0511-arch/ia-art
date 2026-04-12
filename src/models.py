"""
Modelos de dados do Video AI Creator.
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional


class VideoFormat(Enum):
    TIKTOK    = "tiktok"
    INSTAGRAM = "instagram"
    YOUTUBE   = "youtube"


FORMAT_SPECS = {
    VideoFormat.TIKTOK: {
        "width": 1080, "height": 1920,
        "fps": 30, "aspect_ratio": "9:16",
        "label": "TikTok",
    },
    VideoFormat.INSTAGRAM: {
        "width": 1080, "height": 1080,
        "fps": 30, "aspect_ratio": "1:1",
        "label": "Instagram",
    },
    VideoFormat.YOUTUBE: {
        "width": 1920, "height": 1080,
        "fps": 30, "aspect_ratio": "16:9",
        "label": "YouTube",
    },
}


@dataclass
class TrendingInfo:
    """Informações de tendências pesquisadas."""
    topic: str
    trending_angle: str          # Ângulo em alta sobre o tema
    key_points: List[str]        # Pontos principais encontrados
    keywords: List[str]          # Palavras-chave relevantes
    source_snippets: List[str]   # Trechos das pesquisas


@dataclass
class VideoScript:
    """Roteiro completo do vídeo."""
    title: str
    narration: str
    segments: List[str]
    tags: List[str]
    description: str             # JSON com descrições por plataforma
    search_queries: List[str]
    estimated_duration: int
    trending_angle: str = ""     # Ângulo de tendência usado


@dataclass
class FootageClip:
    """Clipe de vídeo baixado."""
    path: str
    duration: float
    width: int
    height: int
    query: str = ""
