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
    """Informacoes de tendencias pesquisadas."""
    topic: str
    trending_angle: str
    key_points: List[str]
    keywords: List[str]
    source_snippets: List[str]


@dataclass
class VideoScript:
    """Roteiro completo do video."""
    title: str
    narration: str
    segments: List[str]
    tags: List[str]
    description: str
    search_queries: List[str]
    estimated_duration: int
    trending_angle: str = ""


@dataclass
class FootageClip:
    """Clipe de video baixado."""
    path: str
    duration: float
    width: int
    height: int
    query: str = ""
