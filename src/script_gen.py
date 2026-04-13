"""
Geracao de roteiro usando multiplas IAs:
- Groq (Llama 3.3 70B) → estrutura rapida do roteiro
- Gemini 1.5 Flash → refinamento e otimizacao final

OTIMIZADO: Menos chamadas de API redundantes, fallback sem re-chamada.
"""
import os
import json
import re
from typing import List
from groq import Groq
from google import genai

from .models import VideoScript, TrendingInfo


class ScriptGenerator:
    """
    Usa Groq para gerar o roteiro inicial em alta velocidade,
    depois Gemini refina e adiciona otimizacoes por plataforma.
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
        print(f"      🤖 Groq gerando estrutura do roteiro...")
        draft = self._groq_draft(topic, trending, duration)

        print(f"      ✨ Gemini refinando e otimizando...")
        script = self._gemini_refine(topic, trending, draft, duration)

        return script

    def _groq_draft(self, topic: str, trending: TrendingInfo, duration: int) -> dict:
        key_points = "\n".join(f"- {p}" for p in trending.key_points)
        words_min = int(duration * 2.3)
        words_max = int(duration * 2.7)
        max_tokens = max(1500, words_max * 3)

        # OTIMIZACAO: Prompt mais assertivo para evitar re-chamada de expansao
        prompt = f"""Voce e um roteirista profissional de videos virais.

REGRA MAIS IMPORTANTE: A narracao DEVE ter entre {words_min} e {words_max} palavras.
Conte as palavras antes de responder. Se tiver menos de {words_min}, ADICIONE mais conteudo.
NUNCA entregue menos de {words_min} palavras. Isso e OBRIGATORIO.

TEMA: {topic}
ANGULO VIRAL: {trending.trending_angle}
PONTOS PRINCIPAIS:
{key_points}
DURACAO ALVO: {duration} segundos
PALAVRAS NECESSARIAS: {words_min} a {words_max} palavras

Escreva a narracao de forma natural e fluida em portugues BR.
Use frases completas, exemplos, dados e historias curtas para preencher o tempo.
Adicione transicoes entre paragrafos, perguntas retoricas e chamadas ao publico.

Responda APENAS em JSON (sem texto fora do JSON):
{{
  "title": "titulo chamativo max 60 chars",
  "narration": "narracao COMPLETA com {words_min} a {words_max} palavras em portugues BR",
  "segments": ["legenda impacto 1", "legenda impacto 2", "legenda impacto 3", "legenda impacto 4", "legenda impacto 5"],
  "footage_queries": ["english query 1", "english query 2", "english query 3"]
}}"""

        try:
            resp = self.groq.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.75,
                max_tokens=max_tokens,
            )
            raw = resp.choices[0].message.content.strip()
            match = re.search(r'\{[\s\S]*\}', raw)
            if match:
                data = json.loads(match.group())
                # OTIMIZACAO: Se naracao curta, expande localmente sem nova chamada API
                narration = data.get("narration", "")
                word_count = len(narration.split())
                if word_count < words_min:
                    print(f"      ⚠️  Narracao curta ({word_count}/{words_min}). Expandindo localmente...")
                    data["narration"] = self._expand_locally(
                        data["narration"], topic, trending, words_min
                    )
                return data
        except Exception as e:
            print(f"      ⚠️  Groq draft error: {e}")

        # Fallback robusto
        base = f"Hoje vamos falar sobre {topic}. {trending.trending_angle}. "
        points_text = ". ".join(trending.key_points) + ". "
        narration = base + points_text
        while len(narration.split()) < words_min:
            narration += points_text
        return {
            "title": f"{topic}: O que voce precisa saber",
            "narration": narration,
            "segments": trending.key_points[:5] or [topic],
            "footage_queries": [topic, "lifestyle motivation", "people success"],
        }

    def _expand_locally(
        self, narration: str, topic: str, trending: TrendingInfo, words_min: int
    ) -> str:
        """Expande narracao localmente sem chamada de API extra."""
        extras = [
            f"E importante destacar que {topic} tem ganhado cada vez mais atencao.",
            f"Especialistas recomendam ficar de olho nas novidades sobre {topic}.",
            f"Alem disso, {'. '.join(trending.key_points[:2])}.",
            f"Voce sabia que {topic} pode transformar completamente sua rotina?",
            f"Muitas pessoas ainda nao conhecem todos os beneficios de {topic}.",
            f"Fique ligado porque as tendencias de {topic} estao mudando rapidamente.",
        ]
        idx = 0
        while len(narration.split()) < words_min and idx < len(extras) * 3:
            narration += " " + extras[idx % len(extras)]
            idx += 1
        return narration

    def _gemini_refine(
        self,
        topic: str,
        trending: TrendingInfo,
        draft: dict,
        duration: int,
    ) -> VideoScript:

        keywords_str = ", ".join(trending.keywords[:8])
        words_min = int(duration * 2.3)
        draft_words = len(draft.get("narration", "").split())

        prompt = f"""Voce e um especialista em conteudo viral para redes sociais.

REGRA CRITICA: A narracao final DEVE ter no minimo {words_min} palavras. NAO encurte o texto.

Refine e melhore este roteiro sobre "{topic}" mantendo ou aumentando o tamanho:

RASCUNHO ({draft_words} palavras — mantenha pelo menos {words_min}):
- Titulo: {draft.get('title', '')}
- Narracao: {draft.get('narration', '')}

ANGULO VIRAL: {trending.trending_angle}
KEYWORDS: {keywords_str}

Melhore o estilo, fluidez e impacto. Gere tags e descricoes por plataforma.

Responda APENAS em JSON valido:
{{
  "title": "titulo melhorado",
  "narration": "narracao melhorada com minimo {words_min} palavras em portugues BR",
  "segments": ["legenda 1", "legenda 2", "legenda 3", "legenda 4", "legenda 5"],
  "tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8", "tag9", "tag10"],
  "descriptions": {{
    "youtube": "descricao YouTube otimizada para SEO",
    "instagram": "descricao Instagram com emojis",
    "tiktok": "descricao TikTok com hashtags"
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
                # OTIMIZACAO: Se Gemini encurtou, usa narracao do Groq direto (sem re-chamada)
                gemini_words = len(data.get("narration", "").split())
                if gemini_words < words_min:
                    print(f"      ⚠️  Gemini encurtou ({gemini_words} palavras). Usando rascunho do Groq.")
                    data["narration"] = draft.get("narration", data["narration"])
                words = len(data.get("narration", "").split())
                estimated = max(int(words / 2.4), duration - 3)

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

        # Fallback
        words = len(draft.get("narration", "").split())
        return VideoScript(
            title=draft.get("title", topic),
            narration=draft.get("narration", ""),
            segments=draft.get("segments", []),
            tags=trending.keywords,
            description=json.dumps({
                "youtube": f"{topic} - dicas e tendencias 2025",
                "instagram": f"✨ {topic} em alta! Assista agora",
                "tiktok": f"#{topic.replace(' ', '')} #viral #dicas",
            }, ensure_ascii=False),
            search_queries=draft.get("footage_queries", [topic]),
            estimated_duration=max(int(words / 2.2), duration - 5),
            trending_angle=trending.trending_angle,
        )

    def get_platform_tags(self, script: VideoScript, platform: str) -> List[str]:
        base = script.tags or []
        if platform == "tiktok":
            return [f"#{t.replace(' ', '').replace('#', '')}" for t in base[:8]]
        elif platform == "instagram":
            return [f"#{t.replace(' ', '').replace('#', '')}" for t in base[:15]]
        else:
            return [t.replace("#", "").strip() for t in base[:15]]
