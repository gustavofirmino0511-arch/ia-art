"""
Busca e download de footage gratuito via Pexels API.
"""
import os
import time
import requests
from typing import List, Optional

from .models import FootageClip


class FootageFetcher:
    """Busca e baixa clipes de vídeo gratuitos do Pexels."""

    BASE_URL  = "https://api.pexels.com/videos"
    HEADERS   = {}
    _cache: dict = {}

    def __init__(self, api_key: str):
        self.HEADERS = {"Authorization": api_key}

    def fetch_clips(
        self,
        queries: List[str],
        total_duration: float,
        output_dir: str,
    ) -> List[FootageClip]:
        """Busca e baixa clipes para cobrir a duração total do vídeo."""
        os.makedirs(output_dir, exist_ok=True)

        clips = []
        target_per_query = max(2, int(total_duration / max(len(queries), 1) / 8) + 1)

        for query in queries:
            if len(clips) >= 8:
                break
            found = self._fetch_for_query(query, output_dir, target_per_query)
            clips.extend(found)

        # Fallback se não encontrou nada
        if not clips:
            fallbacks = ["nature landscape", "city timelapse", "abstract light"]
            for q in fallbacks:
                found = self._fetch_for_query(q, output_dir, 2)
                clips.extend(found)
                if clips:
                    break

        return clips

    def _fetch_for_query(
        self, query: str, output_dir: str, max_clips: int
    ) -> List[FootageClip]:
        videos = self._search_videos(query)
        clips = []

        for video in videos[:max_clips]:
            file_url = self._select_best_file(video)
            if not file_url:
                continue
            try:
                path = os.path.join(output_dir, f"{video['id']}.mp4")
                if not os.path.exists(path):
                    self._download_video(file_url, path)

                clips.append(FootageClip(
                    path=path,
                    duration=float(video.get("duration", 10)),
                    width=video.get("width", 1920),
                    height=video.get("height", 1080),
                    query=query,
                ))
            except Exception as e:
                print(f"      ⚠️  Erro ao baixar clipe '{query}': {e}")

        return clips

    def _search_videos(self, query: str) -> List[dict]:
        if query in self._cache:
            return self._cache[query]

        try:
            resp = requests.get(
                f"{self.BASE_URL}/search",
                headers=self.HEADERS,
                params={"query": query, "per_page": 8, "size": "medium"},
                timeout=15,
            )
            resp.raise_for_status()
            videos = resp.json().get("videos", [])
            self._cache[query] = videos
            return videos
        except Exception as e:
            print(f"      ⚠️  Pexels search error '{query}': {e}")
            return []

    def _select_best_file(self, video: dict) -> Optional[str]:
        files = video.get("video_files", [])
        if not files:
            return None

        # Prefere ~1080px, MP4
        mp4 = [f for f in files if f.get("file_type") == "video/mp4"]
        if not mp4:
            mp4 = files

        mp4.sort(key=lambda f: abs((f.get("width") or 0) - 1080))
        return mp4[0].get("link")

    def _download_video(self, url: str, path: str):
        resp = requests.get(url, stream=True, timeout=60)
        resp.raise_for_status()
        with open(path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
