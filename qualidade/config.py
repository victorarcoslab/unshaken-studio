"""Agente de Qualidade (QA) — limites e caminhos. Tudo pode ser trocado por variável de ambiente."""
from __future__ import annotations
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
AGENTES = HERE.parent
DATA = HERE / "data"
QA_DIR = DATA / "qa"
FEEDBACK_DIR = DATA / "feedback"
_E = os.environ.get
QA_DIR = Path(_E("QA_OUT_DIR", QA_DIR))
FEEDBACK_DIR = Path(_E("QA_FEEDBACK_DIR", FEEDBACK_DIR))
SCRIPTS_DIR = Path(_E("QA_SCRIPTS_DIR", AGENTES / "roteirista" / "data" / "scripts"))
NARRATION_DIR = Path(_E("QA_NARRATION_DIR", AGENTES / "narrador" / "data" / "audio"))
VIDEOS_DIR = Path(_E("QA_VIDEOS_DIR", AGENTES / "criador-de-videos" / "data" / "videos"))
SEO_DIR = Path(_E("QA_SEO_DIR", AGENTES / "rei-do-seo" / "data" / "seo"))


def f(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


MIN_SEC, MAX_SEC = f("QA_MIN_SEC", 60.0), f("QA_MAX_SEC", 90.0)
WIDTH, HEIGHT = 1080, 1920
FPS_RANGE = (23.9, 60.1)
MAX_FILE_MB = 280                       # TikTok aceita até 287 MB
LUFS_TARGET, LUFS_TOL = -14.0, 1.5      # padrão das plataformas
TRUE_PEAK_MAX = -0.5                    # dBTP
BLACK_MAX_SEC = 0.25                    # qualquer preto mais longo que isso reprova (fora o último 0,5 s)
FREEZE_MAX_SEC = 0.9                    # a câmera nunca para: imagem parada > 0,9 s reprova
VOICE_MATCH_MEDIAN = f("QA_VOICE_MATCH_MEDIAN", 0.30)   # voz do vídeo x narração do dia (mesma = ~0,45-0,99,
VOICE_MATCH_WINDOW = f("QA_VOICE_MATCH_WINDOW", 0.15)   # outra fala = ~0,0-0,07)
VOICE_MATCH_WINDOWS_OK = 0.9            # fração das janelas de 5 s que precisam bater
VOICE_OFFSET_MAX = 0.35                 # a voz tem de começar no 0 do vídeo (±0,35 s)
SCRIPT_TEXT_RATIO = 0.95                # texto narrado x texto do roteiro
CAPTION_COVERAGE = 0.95                 # palavras da narração que aparecem nas legendas
CAPTION_MEDIAN_ERR, CAPTION_MAX_ERR = 0.15, 0.45   # segundos entre legenda e palavra falada
CAPTION_Y_RANGE = (0.55, 0.82)          # altura da legenda (fração do quadro)
BLANK_FRAME_STD = 6.0                   # quadro liso (sem desenho) reprova
PLACEHOLDER_PROVIDERS = {"placeholder", "mock", "test", "demo"}
DISCLAIMERS = ("not financial advice", "not investment advice", "educational purposes", "for education only",
               "for education and entertainment",
               "not a financial advisor")
MAX_REDOS = int(f("QA_MAX_REDOS", 2))   # refações automáticas por vídeo por dia (o dia sempre termina)
SHEET_COLS, SHEET_ROWS = 4, 3           # 12 quadros por folha de contato

# --- anti-repetição (YouTube: conteúdo "repetitivo / produzido em massa" perde a monetização) ---------------
ORIG_WINDOW_DAYS = int(f("QA_ORIG_WINDOW_DAYS", 45))   # compara com os vídeos dos últimos 45 dias
ORIG_BODY_MAX = 0.42            # mesmo limite do Roteirista para o texto inteiro (sem o CTA)
ORIG_HOOK_MAX = 0.35            # ganchos são curtos: mais rígido
ORIG_TITLE_SKEL_MAX = 0.85      # fórmula do título (números e assunto trocados, molde igual)
ORIG_PAIR_LAST_N, ORIG_PAIR_MAX = 10, 3   # mesma combinação gancho+estrutura no máx. 2x nos últimos 10 vídeos
ORIG_FRAME_HAMMING = 6          # quadros com dHash a ≤6 bits de distância = praticamente a mesma imagem
ORIG_FRAME_DUP_MAX = 0.25       # até 25% de quadros parecidos com vídeos antigos (personagens fixos são normais)
ORIG_SELF_DUP_MAX = 0.35
