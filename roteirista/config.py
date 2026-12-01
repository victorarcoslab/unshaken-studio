"""Configuração do Roteirista (agente #2).

Regras fixas do escritório: nicho = estoicismo no dia a dia (canal Unshaken Tales), idioma = inglês.
Tudo marcado com "PALPITE" é uma escolha inicial para ajustar com dados reais
(ex.: medir a duração real da narração gerada pelo agente de voz).
"""
from pathlib import Path

LANGUAGE = "en"
CHANNEL_NAME = "Unshaken Tales"   # canal de estoicismo, mesmo nome no YouTube e no TikTok
SCRIPTS_PER_DAY = 5

# ---------- Duração ----------
# Regra do the owner: entre 60 e 90 segundos, NUNCA menos de 60.
MIN_SEC = 60
MAX_SEC = 90
# Velocidade de narração em palavras por segundo. PALPITE: narração "Shorts"
# rápida e enérgica fica em ~2.6-2.9 palavras/s. Usamos 2.8 para estimar e
# exigimos uma margem acima de 60 s, para que uma voz mais rápida não fique curta.
WORDS_PER_SEC = 2.8
# Se o Narrador já mediu a velocidade real da voz, usa a medida dele.
_CAL = Path(__file__).resolve().parent.parent / "narrador" / "data" / "calibration.json"
try:
    import json as _json
    WORDS_PER_SEC = float(_json.loads(_CAL.read_text())["words_per_sec_avg"]) or WORDS_PER_SEC
except Exception:  # noqa: BLE001 - sem calibração, fica o palpite
    pass
SAFETY_MIN_SEC = 64          # PALPITE: margem de segurança de 4 s
# A voz pode mudar (Kokoro am_michael a partir de 2026-12-01 fala ~2.93 palavras/s).
# Para o mínimo usamos a voz MAIS RÁPIDA conhecida, para nunca ficar abaixo de 60 s.
FASTEST_KNOWN_WPS = 2.93
WORDS_MIN = int(SAFETY_MIN_SEC * max(WORDS_PER_SEC, FASTEST_KNOWN_WPS))
WORDS_MAX = int(MAX_SEC * WORDS_PER_SEC) - 20     # 231 palavras (deixa ~7 s para pausas)
WORDS_TARGET = (WORDS_MIN + 5, WORDS_MAX - 10)  # faixa ideal pedida ao modelo

# ---------- Anti-repetição ----------
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
SCRIPTS_DIR = DATA_DIR / "scripts"          # saída: YYYY-MM-DD.json
MEMORY_FILE = DATA_DIR / "memory.json"      # tudo que já foi escrito
MEMORY_DAYS = 120                           # PALPITE: janela de comparação
SIMILARITY_REJECT = 0.42   # PALPITE: acima disso o roteiro é "parecido demais"
HOOK_SIMILARITY_REJECT = 0.35  # hooks são curtos; limite mais rígido
TITLE_SKEL_REJECT = 0.85   # fórmula do título igual (regra do Agente de Qualidade)
PAIR_LAST_N, PAIR_MAX = 10, 3  # mesma dupla hook+estrutura: no máx. 2x nos últimos 10 vídeos (QA rejeita a 3ª)
RECENT_PATTERN_DAYS = 7    # tipo de hook / estrutura / CTA não repetem com frequência

# ---------- Caçador de Tendências (agente #1) ----------
HUNTER_DIR = BASE_DIR.parent / "cacador-de-tendencias"
HUNTER_HANDOFF_DIR = HUNTER_DIR / "data" / "handoff"
HUNTER_SNAPSHOT_DIR = HUNTER_DIR / "data" / "snapshots"
MAX_HUNTER_QUESTIONS = 3   # por roteiro
MAX_REPLACEMENTS_PER_DAY = 2

# ---------- Modelo ----------
CLAUDE_MODEL = "claude-opus-5-5"
CLAUDE_EFFORT = "high"     # escrita criativa: vale pensar mais
MAX_FIX_ROUNDS = 3         # tentativas para corrigir duração/similaridade
