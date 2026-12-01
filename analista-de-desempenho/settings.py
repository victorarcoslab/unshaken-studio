"""Analista de Desempenho (agente 7) — ajustes. Nome 'settings' (não 'config') para não colidir com o config.py do
Publicador, cujo cliente do YouTube este agente reutiliza."""
from __future__ import annotations
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
AGENTES = HERE.parent
DATA = HERE / "data"
PUBLISHER = AGENTES / "publicador"
POSTS = PUBLISHER / "data" / "posts.json"
SCRIPTS = AGENTES / "roteirista" / "data" / "scripts"
SEO = AGENTES / "rei-do-seo" / "data" / "seo"
HANDOFF = AGENTES / "cacador-de-tendencias" / "data" / "handoff"
AUDIO = AGENTES / "narrador" / "data" / "audio"
VIDEOS = AGENTES / "criador-de-videos" / "data" / "videos"

METRICS = DATA / "metrics.json"          # medições profundas por post (YouTube Analytics)
DATASET = DATA / "dataset.json"          # uma linha por post: características + resultados
LEARNINGS = DATA / "learnings.json"      # O ARQUIVO que Roteirista, Rei do SEO e Caçador leem
INSIGHTS = DATA / "insights.json"        # notas qualitativas da sessão (via add-insights)
REPORTS = DATA / "reports"

ANALYTICS_MIN_AGE_D = 2      # YouTube Analytics chega com 1-3 dias de atraso
ANALYTICS_MAX_AGE_D = 28     # depois disso a medição congela
HOOK_SEC = 3.0               # "segurou o gancho" = retenção aos 3 s
WINDOW_DAYS = 120            # analisa os posts dos últimos 120 dias
PRIOR_EFFECT_SD = 0.35       # tamanho típico de um efeito (fração do desvio do resultado): encolhe o ruído
MIN_NOISE_FRAC = 0.6         # o ruído nunca é tomado como menor que 70% do desvio total (conservador)
MIN_N = 3                    # menos de 3 vídeos com um valor = "explore" (testar mais)
MIN_N_VERDICT = 8            # só vira "funciona"/"não funciona" com 8+ vídeos daquele valor
PROB_SURE = 0.95             # 95% de chance de o efeito ter o sinal certo (são muitas comparações ao mesmo tempo)
MIN_EFFECT = {               # tamanho mínimo para valer a pena falar
    "perf": 0.12,            # log das views 24 h vs. linha de base (~ +13%)
    "apv": 3.0,              # pontos de % médio assistido
    "hook_hold": 0.03,       # retenção aos 3 s
    "engaged_rate": 0.03,    # views engajadas / views (inverso do 'arrastou pra cima')
    "eng_per_1k": 1.5,       # (likes+comentários+compart.) por 1000 views
    "subs_per_1k": 0.3,
    "search_share": 0.03,
    "completion": 0.01,      # TikTok: fração que viu até o fim
}
ZERO_VIEWS_GRACE_H = 48         # TikTok com 0 views: espera 48 h (atraso do Zernio) antes de chamar de "não entregue"
PERF_CLIP = 2.0                 # limita outliers do perf (±2 em log ≈ 7x) para um vídeo não dominar a análise
OUTCOMES = {
    "perf": "views at 24h vs channel baseline (log)",
    "apv": "average % of the video watched (TikTok: avg watch seconds / length)",
    "hook_hold": "share of viewers still watching at 3s",
    "engaged_rate": "engaged views / views (1 - swipe-away proxy)",
    "eng_per_1k": "likes+comments+shares per 1,000 views",
    "subs_per_1k": "subscribers gained per 1,000 views",
    "search_share": "share of views from YouTube search",
    "completion": "TikTok: share of viewers who watched to the end",
}
# Que resultado cada agente deve olhar primeiro
AGENT_OUTCOMES = {
    "scriptwriter": ["perf", "apv", "hook_hold", "completion", "engaged_rate", "eng_per_1k", "subs_per_1k"],
    "seo_king": ["perf", "engaged_rate", "search_share", "eng_per_1k"],
    "trend_hunter": ["perf", "apv", "subs_per_1k"],
    "video_creator": ["apv", "hook_hold", "completion", "engaged_rate"],
}
AGENTS = list(AGENT_OUTCOMES)


def load_env() -> None:
    for f in (HERE / ".env", PUBLISHER / ".env"):
        if f.exists():
            for line in f.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()
