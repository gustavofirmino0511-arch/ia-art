"""
Pesquisa de tendencias usando DuckDuckGo + Groq (Llama 3).
OTIMIZADO: Queries DuckDuckGo em paralelo.
"""
import os
import json
import re
from typing import List
from concurrent.futures import ThreadPoolExecutor, as_completed
from groq import Groq
from duckduckgo_search import DDGS

from .models import TrendingInfo


class TrendingResearcher:
    """
    Combina busca web (DuckDuckGo) com analise por IA (Groq/Llama 3)
    para descobrir o que esta em alta sobre o tema do video.
    """

    def __init__(self, groq_api_key: str):
        self.client = Groq(api_key=groq_api_key)
        self.model = "llama-3.3-70b-versatile"

    def research(self, topic: str, language: str = "pt-BR") -> TrendingInfo:
        print(f"      🔍 Pesquisando tendencias sobre: '{topic}'...")

        # OTIMIZACAO: Busca web em paralelo
        snippets = self._web_search_parallel(topic, language)

        # Groq analisa os resultados
        analysis = self._analyze_with_groq(topic, snippets, language)

        return TrendingInfo(
            topic=topic,
            trending_angle=analysis.get("trending_angle", topic),
            key_points=analysis.get("key_points", []),
            keywords=analysis.get("keywords", [topic]),
            source_snippets=snippets[:5],
        )

    def _web_search_parallel(self, topic: str, language: str) -> List[str]:
        """Busca conteudo recente em paralelo com ThreadPoolExecutor."""
        queries = [
            f"{topic} tendencias 2025",
            f"{topic} dicas novidades",
        ]

        snippets = []

        def search_one(query: str) -> List[str]:
            results_snippets = []
            try:
                with DDGS() as ddgs:
                    results = list(ddgs.text(
                        query,
                        region="br-pt",
                        safesearch="moderate",
                        max_results=4,
                    ))
                    for r in results:
                        body = r.get("body", "").strip()
                        if body and len(body) > 40:
                            results_snippets.append(body[:400])
            except Exception as e:
                print(f"      ⚠️  Busca web limitada: {e}")
            return results_snippets

        # OTIMIZACAO: Queries em paralelo
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(search_one, q) for q in queries]
            for future in as_completed(futures):
                try:
                    snippets.extend(future.result())
                except Exception:
                    pass

        return snippets[:8] if snippets else [f"Conteudo sobre {topic}"]

    def _analyze_with_groq(
        self, topic: str, snippets: List[str], language: str
    ) -> dict:
        snippets_text = "\n\n".join(
            f"[{i+1}] {s}" for i, s in enumerate(snippets[:6])
        )

        prompt = f"""Voce e um especialista em criacao de conteudo viral para redes sociais.

Analise esses resultados de pesquisa sobre "{topic}" e identifique:
1. O angulo mais viral/em alta para um video curto
2. Os 4 pontos principais mais interessantes para o publico
3. As 8 palavras-chave mais relevantes para SEO

Resultados da pesquisa:
{snippets_text}

Responda APENAS com JSON valido neste formato exato:
{{
  "trending_angle": "string com o angulo mais viral (max 80 chars)",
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
            match = re.search(r'\{[\s\S]*\}', raw)
            if match:
                return json.loads(match.group())
        except Exception as e:
            print(f"      ⚠️  Analise Groq limitada: {e}")

        return {
            "trending_angle": f"Tudo sobre {topic}: o que voce precisa saber",
            "key_points": [
                f"O que e {topic} e por que importa",
                f"Principais beneficios e dicas de {topic}",
                f"Erros comuns sobre {topic}",
                f"Como aplicar {topic} no seu dia a dia",
            ],
            "keywords": [topic, "dicas", "saude", "bem-estar", "2025", "viral", "tendencia", "novidade"],
        }
