"""
Pesquisa de tendências usando DuckDuckGo + Groq (Llama 3).
Descobre o que está em alta sobre qualquer tema antes de gerar o vídeo.
"""
import os
import json
import re
from typing import List
from groq import Groq
from duckduckgo_search import DDGS

from .models import TrendingInfo


class TrendingResearcher:
    """
    Combina busca web (DuckDuckGo) com análise por IA (Groq/Llama 3)
    para descobrir o que está em alta sobre o tema do vídeo.
    """

    def __init__(self, groq_api_key: str):
        self.client = Groq(api_key=groq_api_key)
        self.model = "llama-3.3-70b-versatile"

    def research(self, topic: str, language: str = "pt-BR") -> TrendingInfo:
        """
        Pesquisa tendências sobre o tema e retorna insights estruturados.
        """
        print(f"      🔍 Pesquisando tendências sobre: '{topic}'...")

        # 1. Busca web com DuckDuckGo
        snippets = self._web_search(topic, language)

        # 2. Groq analisa os resultados e identifica tendências
        analysis = self._analyze_with_groq(topic, snippets, language)

        return TrendingInfo(
            topic=topic,
            trending_angle=analysis.get("trending_angle", topic),
            key_points=analysis.get("key_points", []),
            keywords=analysis.get("keywords", [topic]),
            source_snippets=snippets[:5],
        )

    def _web_search(self, topic: str, language: str) -> List[str]:
        """Busca conteúdo recente sobre o tema no DuckDuckGo."""
        snippets = []

        # Queries variadas para capturar diferentes ângulos
        queries = [
            f"{topic} tendências 2025",
            f"{topic} dicas novidades",
            f"{topic} o que está em alta",
        ]

        try:
            with DDGS() as ddgs:
                for query in queries[:2]:
                    results = list(ddgs.text(
                        query,
                        region="br-pt",
                        safesearch="moderate",
                        max_results=4,
                    ))
                    for r in results:
                        body = r.get("body", "").strip()
                        if body and len(body) > 40:
                            snippets.append(body[:400])
        except Exception as e:
            print(f"      ⚠️  Busca web limitada: {e}")

        return snippets[:8] if snippets else [f"Conteúdo sobre {topic}"]

    def _analyze_with_groq(
        self, topic: str, snippets: List[str], language: str
    ) -> dict:
        """Usa Groq/Llama 3 para analisar as tendências e extrair insights."""

        snippets_text = "\n\n".join(
            f"[{i+1}] {s}" for i, s in enumerate(snippets[:6])
        )

        prompt = f"""Você é um especialista em criação de conteúdo viral para redes sociais.

Analise esses resultados de pesquisa sobre "{topic}" e identifique:
1. O ângulo mais viral/em alta para um vídeo curto
2. Os 4 pontos principais mais interessantes para o público
3. As 8 palavras-chave mais relevantes para SEO

Resultados da pesquisa:
{snippets_text}

Responda APENAS com JSON válido neste formato exato:
{{
  "trending_angle": "string com o ângulo mais viral (max 80 chars)",
  "key_points": ["ponto 1", "ponto 2", "ponto 3", "ponto 4"],
  "keywords": ["kw1", "kw2", "kw3", "kw4", "kw5", "kw6", "kw7", "kw8"]
}}"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                max_tokens=500,
            )
            raw = response.choices[0].message.content.strip()

            # Extrai JSON mesmo se vier com texto em volta
            match = re.search(r'\{[\s\S]*\}', raw)
            if match:
                return json.loads(match.group())
        except Exception as e:
            print(f"      ⚠️  Análise Groq limitada: {e}")

        return {
            "trending_angle": f"Tudo sobre {topic}: o que você precisa saber",
            "key_points": [
                f"O que é {topic} e por que importa",
                f"Principais benefícios e dicas de {topic}",
                f"Erros comuns sobre {topic}",
                f"Como aplicar {topic} no seu dia a dia",
            ],
            "keywords": [topic, "dicas", "saúde", "bem-estar", "2025", "viral", "tendência", "novidade"],
        }
