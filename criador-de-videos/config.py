"""Configuração do Criador de Vídeos (agente #3).

Entrada: narração do Narrador (agente #4) + roteiro do Roteirista (agente #2).
Saída: 1 MP4 vertical 1080x1920 por roteiro, pronto para TikTok / YouTube Shorts.

Tudo marcado com PALPITE é escolha inicial, para ajustar depois de ver vídeos reais.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
AGENTS_DIR = BASE_DIR.parent
DATA_DIR = BASE_DIR / "data"
VIDEOS_DIR = DATA_DIR / "videos"            # saída: data/videos/AAAA-MM-DD/slot-N.mp4 + manifest.json
CACHE_DIR = DATA_DIR / "cache"              # imagens geradas (reaproveita se o prompt for o mesmo)
ASSETS_DIR = BASE_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
MUSIC_DIR = ASSETS_DIR / "music"            # trilhas livres de direitos, colocadas pelo the owner (.mp3/.wav)

NARRATION_DIR = AGENTS_DIR / "narrador" / "data" / "audio"     # AAAA-MM-DD/manifest.json
SCRIPTS_DIR = AGENTS_DIR / "roteirista" / "data" / "scripts"   # AAAA-MM-DD.json

# ---------- Vídeo (maior qualidade possível) ----------
WIDTH, HEIGHT = 1080, 1920
FPS = 30                   # a referência é 30 fps. 60 fps dobra o tempo de render e quase não muda nada em cenas ilustradas.
OVERSCAN = 1.30            # PALPITE: a imagem-fonte é 30% maior que o quadro, para a câmera ter espaço para se mover
X264 = dict(preset="slow", crf="14", profile="high", level="4.2", pix_fmt="yuv420p")  # CRF 14 ≈ visualmente sem perdas
AUDIO_RATE = 48000
AUDIO_BITRATE = "320k"
LOUDNESS_LUFS = -14.0      # alvo comum de TikTok/YouTube
TRUE_PEAK = -1.5

MIN_SEC, MAX_SEC = 60, 90  # regra do the owner: nunca menos de 60 s
TAIL_SEC = 0.35            # respiro depois da última palavra

# ---------- Tomadas (shots) ----------
# A referência troca de enquadramento a cada ~2-3 s e a câmera nunca para.
SHOT_MIN, SHOT_TARGET, SHOT_MAX = (2.4, 3.4, 4.4) if os.environ.get("VIDEO_ENGINE") == "traco" else (1.6, 2.6, 3.6)   # segundos (PALPITE calibrado a olho na referência)
CAMERA_MOVES = ["push_in", "pull_out", "pan_left", "pan_right", "tilt_up", "tilt_down", "push_in_left", "push_in_right"]
TRANSITIONS = ["cut", "whip_left", "whip_right", "whip_up", "flash", "dissolve"]
TRANSITION_FRAMES = {"whip_left": 6, "whip_right": 6, "whip_up": 6, "flash": 5, "dissolve": 8, "cut": 0}

# ---------- Legendas ----------
CAPTION_FONT_FILE = FONTS_DIR / "Montserrat-ExtraBold.ttf"   # PALPITE: a da referência é uma sans geométrica bem pesada
CAPTION_FONT_NAME = "Montserrat ExtraBold"
CAPTION_SIZE = 104                 # px no quadro 1080x1920
CAPTION_Y = 1350                  # centro vertical (~70% da altura), igual à referência
CAPTION_MAX_WORDS = 2
CAPTION_MAX_CHARS = 16
CAPTION_MIN_SEC = 0.22
CAPTION_GAP_HOLD = 0.35           # pausas menores que isso: a legenda anterior fica até a próxima entrar
CAPTION_OUTLINE = 6
CAPTION_SHADOW = 3
CAPTION_EMPHASIS_COLOR = "&H004DD8FF"   # ASS é &HAABBGGRR -> amarelo quente #FFD84D, só em números/palavras-chave
CAPTION_POP_MS = 90               # entrada sutil 94% -> 100%; nada de quique exagerado

# ---------- Áudio ----------
MUSIC_DB = -21.0                  # trilha sob a voz (antes do ducking)
DUCK_RATIO = 6
SFX_WHOOSH = True                 # whoosh curto e baixo nas transições "whip" (gerado localmente)
SFX_DB = -24.0

# ---------- Visuais ----------
# "blender" = cenas 3D grátis (padrão). "placeholder" = desenho rápido só para testar o pipeline.
# "openai" = gpt-image (pago, precisa de OPENAI_API_KEY). Só roda com ALLOW_PAID=1.
IMAGE_PROVIDER = "blender"      # grátis: cenas 3D montadas por código e renderizadas no Blender
IMAGE_SIZE = (1024, 1536)         # retrato 2:3; reescalado com qualidade para 1404x2496 (1080x1920 x OVERSCAN)

# ---------- Planejador de tomadas (Claude) ----------
CLAUDE_MODEL = "claude-opus-5-5"
CLAUDE_EFFORT = "medium"

# ---------- Blender (cenas 3D grátis, feitas pelo Claude como código) ----------
BLENDER_SAMPLES = 24          # + denoiser OIDN; mais amostras = menos ruído e mais tempo
import os as _os
BLENDER_RES_PERCENT = int(_os.environ.get("BLENDER_RES_PERCENT", "75"))     # % de 1404x2496 (quadro x OVERSCAN); 75% ≈ 1053x1872, ampliado com LANCZOS

CHANNEL_NAME = "Unshaken Tales"   # nome do canal (YouTube e TikTok), usado na marca das capas
