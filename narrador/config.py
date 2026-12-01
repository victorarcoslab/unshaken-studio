"""Configuração do Narrador (agente #4).

Tudo marcado com PALPITE é escolha inicial, para ajustar ouvindo amostras reais.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
AUDIO_DIR = DATA_DIR / "audio"   # data/audio/AAAA-MM-DD/{slot-N.mp3, slot-N.alignment.json, manifest.json}
CALIBRATION_FILE = DATA_DIR / "calibration.json"  # palavras/s medidas (para o Roteirista)

# Entrada: roteiros do agente #2
SCRIPTS_DIR = BASE_DIR.parent / "roteirista" / "data" / "scripts"

# ---------- ElevenLabs ----------
API_BASE = "https://api.elevenlabs.io"
API_KEY_ENV = "ELEVENLABS_API_KEY"

def api_key() -> str | None:
    return os.environ.get("ESTOICO_" + API_KEY_ENV)   # canal estoico: nunca gasta os créditos da ElevenLabs do canal 1

# DECIDIDO pelo the owner em 2026-11-27: voz principal = Brian, speed 1.03
# (a narração de teste slot-1 de 2026-11-27).
VOICE_ID = os.environ.get("NARRATOR_VOICE_ID", "nPczCjzI2devNBz1zQrb")  # Brian
VOICE_NAME = os.environ.get("NARRATOR_VOICE_NAME", "Brian")
CANDIDATE_VOICES = {
    "Brian": "nPczCjzI2devNBz1zQrb",
    "George": "JBFqnCBsd6RMkjVDRZzb",
    "Adam": "pNInz6obpgDQGcFmaJgB",
    "Daniel": "onwK4e9ZLuTAKqWW03F9",
}

# Motor: "v2" = eleven_multilingual_v2 (estável; variação só por roteiro via TONE_PRESETS)
#        "v3" = eleven_v3 (mais expressivo; cada beat ganha uma tag de emoção [..] do roteiro)
#        "kokoro" = Kokoro-82M, grátis e local (PADRÃO desde 2026-11-28: plano Starter da ElevenLabs
#                   não cobre 150 vídeos/mês e não há orçamento)
ENGINE = os.environ.get("NARRATOR_ENGINE", "kokoro")
MODEL_IDS = {"v2": "eleven_multilingual_v2", "v3": "eleven_v3", "kokoro": "kokoro-82m-v1.0"}
MODEL_ID = MODEL_IDS[ENGINE]
# Se a ElevenLabs falhar (créditos acabaram, chave inválida...), narra com Kokoro em vez de falhar.
FALLBACK_TO_KOKORO = True

# ---------- Kokoro (grátis) ----------
KOKORO_PYTHON = os.environ.get("KOKORO_PYTHON", "/root/.venvs/kokoro/bin/python")   # criado por setup_kokoro.sh
# DECIDIDO (owner, 2026-11-28): am_michael, voz masculina americana, a mais próxima do Brian.
# Alternativas: am_fenrir, am_onyx (mais grave), am_puck, bm_george (britânico).
KOKORO_VOICE = os.environ.get("ESTOICO_KOKORO_VOICE", "am_fenrir")   # canal estoico: voz masculina mais grave e calma (canal 1 = am_michael)
KOKORO_MAX_RETRIES = 3   # grátis: pode tentar mais vezes acertar 60-90 s
# Emoção do beat (texto livre do Roteirista) -> ajuste de velocidade daquele trecho. PALPITE.
EMOTION_SPEED = [
    (("slow", "slower", "low", "calm", "sincere", "serious", "tense", "whisper", "somber", "reflective"), -0.06),
    (("fast", "faster", "quick", "urgent", "excited", "building", "energetic", "punchy", "hype"), +0.05),
]
# Pausa depois de cada tipo de beat (s): respiro natural entre ideias.
BEAT_PAUSE = {"hook": 0.35, "setup": 0.25, "rehook": 0.40, "body": 0.25, "payoff": 0.35, "cta": 0.0}

# ---------- Variação de entrega por história (anti "conteúdo repetitivo") ----------
# O Roteirista manda delivery = {tone, pace, note} por roteiro e beats[].emotion por beat.
# PALPITE: valores ajustados de ouvido a partir do preset base abaixo.
TONE_PRESETS = {
    "playful":        {"stability": 0.38, "style": 0.35, "speed": 1.06},
    "suspenseful":    {"stability": 0.55, "style": 0.25, "speed": 0.97},
    "warm":           {"stability": 0.50, "style": 0.20, "speed": 1.01},
    "urgent":         {"stability": 0.40, "style": 0.35, "speed": 1.08},
    "deadpan":        {"stability": 0.70, "style": 0.05, "speed": 1.00},
    "inspiring":      {"stability": 0.42, "style": 0.40, "speed": 1.02},
    "conspiratorial": {"stability": 0.50, "style": 0.30, "speed": 0.98},
    "calm_expert":    {"stability": 0.65, "style": 0.10, "speed": 0.99},
}
PACE_SPEED_DELTA = {"fast": 0.04, "medium": 0.0, "slow_build": -0.03}
DEFAULT_DELIVERY = {"tone": "warm", "pace": "medium"}   # roteiros antigos sem delivery
V3_STABILITY = 0.5   # v3 só aceita 0.0 (criativo), 0.5 (natural), 1.0 (robusto)

# PALPITE: um pouco menos de estabilidade dá mais emoção sem soar instável;
# style baixo evita exagero; speed levemente acima de 1 para ritmo de Shorts.
VOICE_SETTINGS = {
    "stability": 0.45,
    "similarity_boost": 0.80,
    "style": 0.20,
    "use_speaker_boost": True,
    "speed": 1.03,
}
SPEED_MIN, SPEED_MAX = 0.85, 1.15   # limites que ainda soam naturais

# Maior qualidade: MP3 44.1 kHz 192 kbps (exige plano Creator ou acima).
# Se a conta não permitir, cai para 128 kbps automaticamente.
OUTPUT_FORMAT = "mp3_44100_192"
FALLBACK_OUTPUT_FORMAT = "mp3_44100_128"
SEED = 4242   # mesma seed = narrações mais consistentes entre regerações

# ---------- Duração (regra do the owner: 60-90 s, nunca menos de 60) ----------
MIN_SEC = 61.0   # Auditor do Canal 2026-11-28: TikTok Creator Rewards só paga vídeos com MAIS de 1 min (margem de 1 s)
MAX_SEC = 90.0
TARGET_MIN_SEC = 63.0   # ao corrigir a velocidade, mira um pouco acima de 61 (Auditor do Canal)
TARGET_MAX_SEC = 88.0
MAX_RETRIES = 1         # cada nova tentativa gasta créditos

# ---------- Legendas (sugestão para o Criador de Vídeo) ----------
CHUNK_MAX_WORDS = 3          # PALPITE: 1-3 palavras por vez lê natural, sem parecer forçado
CHUNK_MAX_SEC = 1.2
CHUNK_BREAK_GAP_SEC = 0.22   # pausa maior que isso quebra o bloco
