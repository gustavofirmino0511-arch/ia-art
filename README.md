---
title: Video AI Creator
emoji: 🎬
colorFrom: red
colorTo: orange
sdk: gradio
sdk_version: "4.44.0"
app_file: app.py
pinned: true
---

# 🎬 Video AI Creator

Cria vídeos profissionais com IA em segundos. Pesquisa o que está em alta, gera roteiro, narração e edita o vídeo automaticamente.

## Como usar

1. Digite o tema do vídeo (ex: "nutrição", "investimentos", "academia")
2. Escolha duração, voz e formato
3. Clique em **Gerar Vídeo**
4. Baixe o vídeo pronto!

## Stack de IAs

| IA | Função |
|---|---|
| 🔍 DuckDuckGo | Pesquisa tendências na web |
| ⚡ Groq (Llama 3.3 70B) | Análise de tendências + rascunho do roteiro |
| ✨ Gemini 1.5 Flash | Refinamento e otimização do roteiro |
| 🎙️ Edge TTS | Narração em 12 vozes PT-BR |
| 🎬 Pexels | Footage de vídeo gratuito |
| 🎞️ MoviePy | Edição e renderização final |

## Configuração (Secrets no HF Spaces)

Adicione as seguintes variáveis em **Settings → Variables and Secrets**:

- `GROQ_API_KEY` — [console.groq.com](https://console.groq.com) (gratuito)
- `GEMINI_API_KEY` — [aistudio.google.com](https://aistudio.google.com) (gratuito)
- `PEXELS_API_KEY` — [pexels.com/api](https://www.pexels.com/api/) (gratuito)
