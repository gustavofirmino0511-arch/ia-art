"""
Busca e download de footage gratuito via Pexels API.
OTIMIZADO: Downloads em paralelo com ThreadPoolExecutor.
"""
import os
import requests
from typing import List, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

from .models import FootageClip


class FootageFetcher:
    """Busca e baixa clipes de video gratuitos do Pexels — com downloads paralelos."""

    BASE_URL  = "https://api.pexels.com/videos"
    HEADERS   = {}
    _cache: dict = {}

    # Numero maximo de downloads simultaneos
    MAX_WORKERS = 4

    def __init__(self, api_key: str):
        self.HEADERS = {"Authorization": api_key}

    def fetch_clips(
        self,
        queries: List[str],
        total_duration: float,
        output_dir: str,
    ) -> List[FootageClip]:
        """Busca e baixa clipes para cobrir a duracao total do video."""
        os.makedirs(output_dir, exist_ok=True)

        # OTIMIZACAO: Busca metadados de todas as queries em paralelo
        all_videos = []
        with ThreadPoolExecutor(max_workers=self.MAX_WORKERS) as executor:
            futures = {
                executor.submit(self._search_videos, q): q
                for q in queries[:4]  # Limita a 4 queries
            }
            for future in as_completed(futures):
                try:
                    videos = future.result()
                    all_videos.extend(
                        (v, futures[future]) for v in videos[:3]  # Max 3 por query
                    )
                except Exception:
                    pass

        # Limita total de clipes
        max_clips = min(6, max(2, int(total_duration / 10)))
        all_videos = all_videos[:max_clips]

        if not all_videos:
            # Fallback
            fallbacks = ["nature landscape", "city timelapse", "abstract light"]
            for q in fallbacks:
                videos = self._search_videos(q)
                all_videos.extend((v, q) for v in videos[:2])
                if all_videos:
                    break

        # OTIMIZACAO: Downloads em paralelo
        clips = []
        with ThreadPoolExecutor(max_workers=self.MAX_WORKERS) as executor:
            futures = {}
            for video, query in all_videos:
                file_url = self._select_best_file(video)
                if not file_url:
                    continue
                path = os.path.join(output_dir, f"{video['id']}.mp4")
                if os.path.exists(path):
                    # Ja baixado, add direto
                    clips.append(FootageClip(
                        path=path,
                        duration=float(video.get("duration", 10)),
                        width=video.get("width", 1920),
                        height=video.get("height", 1080),
                        query=query,
                    ))
                    continue
                fut = executor.submit(self._download_video, file_url, path)
                futures[fut] = (video, query, path)

            for future in as_completed(futures):
                video, query, path = futures[future]
                try:
                    future.result()
                    clips.append(FootageClip(
                        path=path,
                        duration=float(video.get("duration", 10)),
                        width=video.get("width", 1920),
                        height=video.get("height", 1080),
                        query=query,
                    ))
                except Exception as e:
                    print(f"      ⚠️  Erro ao baixar clipe: {e}")

        return clips

    def _search_videos(self, query: str) -> List[dict]:
        if query in self._cache:
            return self._cache[query]

        try:
            resp = requests.get(
                f"{self.BASE_URL}/search",
                headers=self.HEADERS,
                params={"query": query, "per_page": 4, "size": "medium"},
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

        # OTIMIZACAO: Prefere ~720px em vez de 1080px (menor, mais rapido pra baixar)
        # O FFmpeg vai redimensionar de qualquer forma
        mp4 = [f for f in files if f.get("file_type") == "video/mp4"]
        if not mp4:
            mp4 = files

        mp4.sort(key=lambda f: abs((f.get("width") or 0) - 720))
        return mp4[0].get("link")

    def _download_video(self, url: str, path: str):
        resp = requests.get(url, stream=True, timeout=60)
        resp.raise_for_status()
        with open(path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=32768):  # 32KB chunks (mais rapido)
                f.write(chunk)
