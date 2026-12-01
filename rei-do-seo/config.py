"""Configuração do Rei do SEO (agente #5).

Regras fixas do escritório: nicho = empreendedorismo e finanças, tudo em inglês, 5 vídeos/dia.
Valores marcados "PALPITE" são escolhas iniciais para ajustar quando houver dados de desempenho.
"""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
AGENTS = BASE_DIR.parent
DATA_DIR = BASE_DIR / "data"
SEO_DIR = DATA_DIR / "seo"              # saída: AAAA-MM-DD.json (+ .md legível)
MEMORY_FILE = DATA_DIR / "memory.json"  # títulos e palavras-chave já usados
DRAFTS_DIR = BASE_DIR / "drafts"

# Entradas dos outros agentes
HUNTER_DIR = AGENTS / "cacador-de-tendencias" / "data"
HANDOFF_DIR = HUNTER_DIR / "handoff"
SNAPSHOT_DIR = HUNTER_DIR / "snapshots"
SCRIPTS_DIR = AGENTS / "roteirista" / "data" / "scripts"
AUDIO_DIR = AGENTS / "narrador" / "data" / "audio"
VIDEOS_DIR = AGENTS / "criador-de-videos" / "data" / "videos"

# ---------- Limites das plataformas (oficiais) ----------
YT_TITLE_MAX = 100            # limite do YouTube
YT_DESC_MAX = 5000
YT_TAGS_CHARS_MAX = 500       # soma dos tags (o YouTube conta assim)
TT_CAPTION_MAX = 2200         # limite do TikTok (legenda + hashtags)

# ---------- Boas práticas (PALPITE, ajustar com dados) ----------
YT_TITLE_IDEAL = (35, 70)     # aparece inteiro no feed/pesquisa de Shorts
YT_DESC_HASHTAGS = (2, 4)     # os 3 primeiros aparecem acima do título; #shorts conta
YT_TAGS_COUNT = (6, 15)
TT_HASHTAGS = (3, 6)          # mistura: 1-2 amplas + 2-3 de nicho + 1 em alta
TT_CAPTION_IDEAL_MAX = 300    # legenda curta, com a palavra-chave na 1ª linha
COVER_TEXT_MAX_WORDS = 6
TITLE_VARIANTS = (2, 4)       # alternativas para teste A/B futuro
KEYWORD_FIRST_CHARS = 60      # a palavra-chave principal deve aparecer cedo

TITLE_SIMILARITY_REJECT = 0.72   # PALPITE: título parecido demais com um já usado
MEMORY_DAYS = 120
COMPETITOR_TITLES = 12           # quantos títulos de concorrentes mostrar no contexto

# ---------- Marca (decisão do the owner, 2026-11-27) ----------
CHANNEL_NAME = "Unshaken Tales"          # canal de estoicismo, mesmo nome no YouTube e no TikTok
BRAND_TAG = "unshaken tales"              # sempre entre os tags do YouTube
BRAND_HASHTAG = "unshakentales"           # opcional no TikTok (conta dentro das 3-6)
BRAND_LINE = "Unshaken Tales: everyday problems, Stoic answers, told as short stories."  # penúltima linha da descrição

# Fórmula do título (Agente de Qualidade rejeita >= 0.85 nos últimos 45 dias; usamos margem)
SKELETON_REJECT = 0.80
SKELETON_DAYS = 45
