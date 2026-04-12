"""
Geração de roteiro usando múltiplas IAs:
- Groq (Llama 3.3 70B) → estrutura rápida do roteiro
- Gemini 1.5 Flash → refinamento e otimização final
"""
import os
import json
import re
from typing import List
from groq import Groq
from google import genai
from google.genai import types

from .models import VideoScript, TrendingInfo


class ScriptGenerator:
    """
    Usa Groq para gerar o roteiro inicial em alta velocidade,
    depois Gemini refina e adiciona otimizações por plataforma.
    """

    def __init__(self, groq_api_key: str, gemini_api_key: str):
        self.groq = Groq(api_key=groq_api_key)
        self.gemini = genai.Client(api_key=gemini_api_key)
        self.gemini_model = "gemini-1.5-flash"

    def generate(
        self,
        topic: str,
        trending: TrendingInfo,
        duration: int = 60,
    ) -> VideoScript:
        """Gera roteiro completo usando Groq + Gemini."""

        print(f"      🤖 Groq gerando estrutura do roteiro...")
        draft = self._groq_draft(topic, trending, duration)

        print(f"      ✨ Gemini refinando e otimizando...")
        script = self._gemini_refine(topic, trending, draft, duration)

        return script

    # ── Passo 1: Groq gera o rascunho rápido ──────────────────────

    def _groq_draft(self, topic: str, trending: TrendingInfo, duration: int) -> dict:
        key_points = "\n".join(f"- {p}" for p in trending.key_points)
        words_target = int(duration * 2.2)

        prompt = f"""Crie um roteiro de vídeo viral para redes sociais.

TEMA: {topic}
ÂNGULO VIRAL: {trending.trending_angle}
PONTOS PRINCIPAIS:
{key_points}
DURAÇÃO: ~{duration} segundos ({words_target} palavras na narração)

Crie um roteiro com:
1. Título chamativo (max 60 chars)
2. Narração fluida em português BR com ~{words_target} palavras
3. 5 segmentos de legenda (frases curtas de impacto)
4. 3 queries de busca para footage de vídeo em inglês

Responda APENAS em JSON:
{{
  "title": "...",
  "narration": "...",
  "segments": ["seg1", "seg2", "seg3", "seg4", "seg5"],
  "footage_queries": ["query1", "query2", "query3"]
}}"""

        try:
            resp = self.groq.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.8,
                max_tokens=1200,
            )
            raw = resp.choices[0].message.content.strip()
            match = re.search(r'\{[\s\S]*\}', raw)
            if match:
                return json.loads(match.group())
        except Exception as e:
            print(f"      ⚠️  Groq draft error: {e}")

        return {
            "title": f"{topic}: O que você precisa saber",
            "narration": f"Hoje vamos falar sobre {topic}. {trending.trending_angle}. " + " ".join(trending.key_points),
            "segments": trending.key_points[:5] or [topic],
            "footage_queries": [topic, "health lifestyle", "people success"],
        }

    # ── Passo 2: Gemini refina e gera metadados ───────────────────

    def _gemini_refine(
        self,
        topic: str,
        trending: TrendingInfo,
        draft: dict,
        duration: int,
    ) -> VideoScript:

        keywords_str = ", ".join(trending.keywords[:8])
        prompt = f"""Você é um especialista em conteúdo viral para redes sociais.

Refine e melhore este roteiro de vídeo sobre "{topic}":

RASCUNHO:
- Título: {draft.get('title', '')}
- Narração: {draft.get('narration', '')}
- Segmentos: {draft.get('segments', [])}

ÂNGULO VIRAL: {trending.trending_angle}
KEYWORDS: {keywords_str}
DURAÇÃO ALVO: {duration}s

Melhore a narração para ser mais envolvente e viral.
Gere também tags e descrições otimizadas para cada plataforma.

Responda APENAS em JSON válido:
{{
  "title": "título melhorado",
  "narration": "narração melhorada e envolvente em português BR",
  "segments": ["legenda curta 1", "legenda curta 2", "legenda curta 3", "legenda curta 4", "legenda curta 5"],
  "tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8", "tag9", "tag10"],
  "descriptions": {{
    "youtube": "descrição YouTube (150 chars) com foco em SEO",
    "instagram": "descrição Instagram (100 chars) com emojis",
    "tiktok": "descrição TikTok (80 chars) com hashtags"
  }},
  "footage_queries": {json.dumps(draft.get('footage_queries', [topic]))}
}}"""

        try:
            resp = self.gemini.models.generate_content(
                model=self.gemini_model,
                contents=prompt,
            )
            raw = resp.text.strip()
            match = re.search(r'\{[\s\S]*\}', raw)
            if match:
                data = json.loads(match.group())
                words = len(data.get("narration", "").split())
                estimated = max(int(words / 2.2), duration - 5)

                return VideoScript(
                    title=data.get("title", draft.get("title", topic)),
                    narration=data.get("narration", draft.get("narration", "")),
                    segments=data.get("segments", draft.get("segments", [])),
                    tags=data.get("tags", trending.keywords),
                    description=json.dumps(data.get("descriptions", {}), ensure_ascii=False),
                    search_queries=data.get("footage_queries", draft.get("footage_queries", [topic])),
                    estimated_duration=estimated,
                    trending_angle=trending.trending_angle,
                )
        except Exception as e:
            print(f"      ⚠️  Gemini refine error: {e}")

        # Fallback: usa o rascunho do Groq
        words = len(draft.get("narration", "").split())
        return VideoScript(
            title=draft.get("title", topic),
            narration=draft.get("narration", ""),
            segments=draft.get("segments", []),
            tags=trending.keywords,
            description=json.dumps({
                "youtube": f"{topic} - dicas e tendências 2025",
                "instagram": f"✨ {topic} em alta! Assista agora",
                "tiktok": f"#{topic.replace(' ', '')} #viral #dicas",
            }, ensure_ascii=False),
            search_queries=draft.get("footage_queries", [topic]),
            estimated_duration=max(int(words / 2.2), duration - 5),
            trending_angle=trending.trending_angle,
        )

    def get_platform_tags(self, script: VideoScript, platform: str) -> List[str]:
        """Retorna tags otimizadas por plataforma."""
        base = script.tags or []
        if platform == "tiktok":
            return [f"#{t.replace(' ', '').replace('#', '')}" for t in base[:8]]
        elif platform == "instagram":
            return [f"#{t.replace(' ', '').replace('#', '')}" for t in base[:15]]
        else:
            return [t.replace("#", "").strip() for t in base[:15]]

