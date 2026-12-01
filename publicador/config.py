"""Publicador (agente 6) — configuração. Tudo pode ser trocado por variável de ambiente ou pelo .env da pasta."""
from __future__ import annotations
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
AGENTES = HERE.parent
DATA = HERE / "data"
VIDEOS_DIR = AGENTES / "criador-de-videos" / "data" / "videos"
SEO_DIR = AGENTES / "rei-do-seo" / "data" / "seo"


def _load_env() -> None:
    """CANAL ESTOICO: lê só publicador/.env deste canal e SOBRESCREVE o ambiente, para nunca herdar credenciais do canal 1."""
    for k in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN", "TIKTOK_CLIENT_KEY",
              "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN", "ZERNIO_API_KEY", "ZERNIO_TIKTOK_ACCOUNT_ID", "ZERNIO_ENABLED"):
        os.environ.pop(k, None)
    for f in (HERE / ".env",):
        if not f.exists():
            continue
        for line in f.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k.startswith(("YOUTUBE_", "TIKTOK_CLIENT", "TIKTOK_REFRESH", "ZERNIO_")):
                os.environ[k] = v          # credenciais: sempre as do canal estoico
            else:
                os.environ.setdefault(k, v)


_load_env()


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


# Público: EUA. Os horários testados são no fuso de Nova York (cobre a maior parte da audiência dos EUA).
AUDIENCE_TZ = env("PUBLISHER_TZ", "America/New_York")

# Horários candidatos (hora cheia local, o minuto é sorteado para não cair sempre no :00).
CANDIDATE_HOURS = list(range(7, 24))          # 7h .. 23h
MIN_GAP_MIN = 60                               # distância mínima entre dois posts no mesmo dia/plataforma
LEAD_MIN = 20                                  # o horário escolhido precisa estar pelo menos 20 min no futuro

# Recompensa: visualizações perto de 24 h depois de publicar (log), comparadas com a mediana recente do canal.
REWARD_AGE_H = 24
REWARD_WINDOW_H = (16, 40)                     # aceita medições nessa janela e normaliza para 24 h
BASELINE_N = 15                                # posts anteriores usados como linha de base
NEIGHBOR_WEIGHT = 0.5                          # horas vizinhas (±1 h) contam meio ponto cada (suaviza)
PRIOR_SD = 0.6                                 # incerteza inicial de cada horário (em log de views)
NOISE_SD = 0.8                                 # ruído esperado de um post (estimado dos dados quando houver)
SPLIT_WEEKEND_AFTER = 40                       # com 40+ medições em fim de semana, aprende fim de semana separado

# Palpite inicial (fraco) com base em estudos públicos de horário de Shorts/TikTok nos EUA. Só desempata no começo;
# os testes mandam depois de poucas semanas.
PRIOR_BONUS = {
    "youtube": {12: 0.10, 13: 0.10, 14: 0.10, 15: 0.10, 18: 0.10, 19: 0.15, 20: 0.15, 21: 0.10},
    "tiktok": {7: 0.05, 9: 0.05, 12: 0.10, 13: 0.05, 16: 0.10, 19: 0.15, 20: 0.15, 21: 0.15, 22: 0.10},
}

# --- YouTube -------------------------------------------------------------------------------------------------
YT_CLIENT_ID = env("YOUTUBE_CLIENT_ID")
YT_CLIENT_SECRET = env("YOUTUBE_CLIENT_SECRET")
YT_REFRESH_TOKEN = env("YOUTUBE_REFRESH_TOKEN")
YT_CATEGORY_ID = env("YOUTUBE_CATEGORY_ID", "27")          # 27 = Education
YT_REDIRECT_URI = "http://localhost"
YT_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
# Etiqueta de "conteúdo sintético realista" do YouTube: animação claramente irreal não precisa. Mude para 1 se
# um dia usar imagens realistas de pessoas/lugares reais.
YT_SYNTHETIC = env("YOUTUBE_SYNTHETIC_MEDIA", "0") == "1"

# --- TikTok (pronto, ligado quando houver credenciais) -------------------------------------------------------
TT_CLIENT_KEY = env("TIKTOK_CLIENT_KEY")
TT_CLIENT_SECRET = env("TIKTOK_CLIENT_SECRET")
TT_REFRESH_TOKEN = env("TIKTOK_REFRESH_TOKEN")
TT_REDIRECT_URI = env("TIKTOK_REDIRECT_URI", "https://www.example.com/tiktok-callback")
TT_SCOPES = "user.info.basic,video.publish,video.list"
TT_PRIVACY = env("TIKTOK_PRIVACY", "PUBLIC_TO_EVERYONE")
TT_AIGC = env("TIKTOK_AIGC_LABEL", "1") == "1"             # rótulo "gerado por IA" do TikTok
TT_ENABLED = env("TIKTOK_ENABLED", "1") == "1"
ZERNIO_API_KEY = env("ZERNIO_API_KEY")                       # TikTok via Zernio (ferramenta aprovada, plano grátis)
ZERNIO_TT_ACCOUNT = env("ZERNIO_TIKTOK_ACCOUNT_ID")

MOCK = env("PUBLISHER_MOCK", "0") == "1"


def youtube_ready() -> bool:
    return bool(YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN) or MOCK


def zernio_ready() -> bool:
    return bool(ZERNIO_API_KEY) and env("ZERNIO_ENABLED", "1") == "1"


def tiktok_ready() -> bool:
    return TT_ENABLED and (bool(TT_CLIENT_KEY and TT_CLIENT_SECRET and TT_REFRESH_TOKEN) or MOCK)
