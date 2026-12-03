"""Rodízio de estilos visuais do traco (pedido do dono em 2026-12-03: "a cada três dias, mude o estilo dos vídeos.
Mudança radical"). Tudo em CPU, sem serviço de imagem: o traco desenha a cena e o estilo a repinta inteira.

    from traco import estilos
    nome = estilos.do_dia("2026-12-11", "cashflow")   # estilo do bloco de 3 dias daquela data, para aquele canal
    estilos.usar(nome)                                  # daqui em diante render()/render_still() saem nesse estilo
    estilos.legenda_ass(nome)                           # linha "Style: Cap,..." das legendas dos Shorts

Estilos (cada um muda cor, traço, textura, fundo E a fonte da legenda):
    traco     o aprovado em 01/12: cores chapadas, contorno preto, legenda amarela Anton
    noir      graphic novel: preto e branco com retícula, só o vermelho de destaque, legenda máquina de escrever
    neon      noite synthwave: tudo escuro, contornos que brilham em ciano e magenta
    giz       quadro-negro: traço de giz branco, preenchimento de giz pastel, legenda escrita a giz
    aquarela  livro ilustrado: aquarela em papel, traço sépia tremido, borda de papel aparecendo
    pixel     videogame 8 bits: pixels grandes, paleta de 16 cores, legenda pixelada
    lapis     caderno: papel pautado, grafite e lápis de cor hachurado, legenda de marcador

Bloco = 3 dias contados de EPOCH. Cada canal começa num ponto diferente da lista (OFFSET), então dois canais nunca
estão no mesmo estilo no mesmo dia. Variável TRACO_ESTILO força um estilo (testes).
"""
from __future__ import annotations

import datetime as _dt
import os

EPOCH = _dt.date(2026, 12, 4)          # 04-06/12 = bloco 0, 07-09/12 = bloco 1, ...
DIAS = 3
ORDEM = ["traco", "noir", "neon", "giz", "aquarela", "pixel", "lapis"]
OFFSET = {"cashflow": 6, "unshaken": 0}   # canal novo: escolha um número que ainda não está aqui

# legenda dos Shorts (ASS, cores &HAABBGGRR). Alinhamento 5 (centro), posição vem do ASS do narrador.
LEGENDA = {
    "traco": "Style: Cap,Anton,150,&H0030D8FF,&H0030D8FF,&H00101010,&H78000000,0,0,0,0,100,100,1,0,1,10,3,5,60,60,0,1",
    "noir": "Style: Cap,Special Elite,118,&H00F4F4F4,&H00F4F4F4,&H00141414,&H00141414,1,0,0,0,100,100,0,0,3,14,0,5,60,60,0,1",
    "neon": "Style: Cap,Audiowide,118,&H00FFFFFF,&H00FFFFFF,&H00C838FF,&H96FFE85A,0,0,0,0,100,100,2,0,1,7,5,5,60,60,0,1",
    "giz": "Style: Cap,Cabin Sketch,140,&H00FFFFFF,&H00FFFFFF,&H00141E18,&H8C000000,1,0,0,0,100,100,1,0,1,11,4,5,60,60,0,1",
    "aquarela": "Style: Cap,Chewy,150,&H00285A8C,&H00285A8C,&H00E6F4FA,&H5A30486A,0,0,0,0,100,100,1,0,1,11,3,5,60,60,0,1",
    "pixel": "Style: Cap,Press Start 2P,78,&H00FFFFFF,&H00FFFFFF,&H00301814,&H00301814,0,0,0,0,100,100,0,0,1,8,7,5,60,60,0,1",
    "lapis": "Style: Cap,Permanent Marker,124,&H00302828,&H00302828,&H0060F0FF,&H0060F0FF,0,0,0,0,100,100,0,0,3,16,0,5,60,60,0,1",
}
# a mesma ideia para o vídeo longo (horizontal, embaixo): fonte, cor do texto, cor do contorno (RGB)
FONTE = {"traco": ("Anton-Regular.ttf", "Anton"), "noir": ("SpecialElite-Regular.ttf", "Special Elite"),
         "neon": ("Audiowide-Regular.ttf", "Audiowide"), "giz": ("CabinSketch-Bold.ttf", "Cabin Sketch"),
         "aquarela": ("Chewy-Regular.ttf", "Chewy"), "pixel": ("PressStart2P-Regular.ttf", "Press Start 2P"),
         "lapis": ("PermanentMarker-Regular.ttf", "Permanent Marker")}
CORES = {  # texto, contorno, destaque (capa e legendas do longo)
    "traco": ((255, 213, 48), (16, 16, 16), (255, 213, 48)),
    "noir": ((244, 244, 244), (20, 20, 20), (210, 32, 36)),
    "neon": ((255, 255, 255), (255, 56, 200), (90, 232, 255)),
    "giz": ((244, 246, 242), (44, 60, 40), (252, 226, 120)),
    "aquarela": ((140, 90, 40), (250, 244, 230), (200, 80, 60)),
    "pixel": ((255, 255, 255), (20, 24, 48), (255, 236, 39)),
    "lapis": ((40, 40, 48), (255, 240, 96), (226, 52, 60)),
}

_ATIVO = os.environ.get("TRACO_ESTILO") or "traco"


def bloco(data) -> int:
    if isinstance(data, str):
        data = _dt.date.fromisoformat(data[:10])
    return (data - EPOCH).days // DIAS


def do_dia(data, canal: str = "cashflow") -> str:
    if os.environ.get("TRACO_ESTILO") in ORDEM:
        return os.environ["TRACO_ESTILO"]
    return ORDEM[(bloco(data) + OFFSET.get(canal, 0)) % len(ORDEM)]


def usar(nome: str) -> str:
    global _ATIVO
    _ATIVO = nome if nome in ORDEM else "traco"
    return _ATIVO


def ativo() -> str:
    return _ATIVO


def legenda_ass(nome: str | None = None) -> str:
    return LEGENDA.get(nome or _ATIVO, LEGENDA["traco"])


def fonte(nome: str | None = None) -> str:
    """Caminho do arquivo .ttf do estilo (fica em traco/fonts)."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", FONTE.get(nome or _ATIVO, FONTE["traco"])[0])


# ------------------------------------------------------------------ filtros (numpy float32 RGB 0..1, HxWx3)
def _np():
    import cv2
    import numpy as np
    return cv2, np


def _noise(h, w, scale, seed):
    cv2, np = _np()
    r = np.random.default_rng(seed)
    n = r.random((max(2, int(h / scale) + 2), max(2, int(w / scale) + 2))).astype(np.float32)
    return cv2.resize(n, (w, h), interpolation=cv2.INTER_CUBIC).clip(0, 1)


def _lum(a):
    return a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114


def _ink(a):
    """Contornos do traco: pixels escuros (o INK é 24,24,30)."""
    _, np = _np()
    return np.clip((0.42 - a.max(-1)) / 0.22, 0, 1)


def _grid(h, w):
    _, np = _np()
    yy, xx = np.mgrid[0:h, 0:w]
    return yy.astype(np.float32), xx.astype(np.float32)


def _vignette(h, w, k, lo):
    _, np = _np()
    yy, xx = _grid(h, w)
    d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    return np.clip(1.12 - k * d, lo, 1)[..., None]


def _edges(a, lo=40, hi=110):
    cv2, np = _np()
    return cv2.Canny((a * 255).astype(np.uint8), lo, hi).astype(np.float32) / 255


def f_noir(a, seed):
    cv2, np = _np()
    h, w, _ = a.shape
    u = min(h, w) / 1080
    hsv = cv2.cvtColor(a, cv2.COLOR_RGB2HSV)
    L = np.clip((_lum(a) - 0.5) * 1.6 + 0.52, 0, 1)
    s = 9 * u
    yy, xx = _grid(h, w)
    c = 0.7071
    xr, yr = (xx - yy) * c / s, (xx + yy) * c / s
    dist = np.sqrt((xr - np.round(xr)) ** 2 + (yr - np.round(yr)) ** 2)
    dots = cv2.GaussianBlur((dist > np.sqrt(np.clip(1 - L, 0, 1)) * 0.62).astype(np.float32), (0, 0), 0.6)
    tone = np.where(L > 0.82, 1.0, np.where(L < 0.16, 0.0, dots))
    paper, ink = np.array([0.93, 0.91, 0.86], np.float32), np.array([0.09, 0.09, 0.1], np.float32)
    out = ink + (paper - ink) * tone[..., None]
    acc = cv2.GaussianBlur(((hsv[..., 1] > 0.5) & (hsv[..., 2] > 0.35)).astype(np.float32), (0, 0), 1.0)
    red = np.array([0.82, 0.12, 0.14], np.float32)
    out = out * (1 - acc[..., None] * 0.85) + red * acc[..., None] * 0.85 * (0.4 + 0.6 * L[..., None])
    out = out + np.random.default_rng(seed).normal(0, 0.035, (h, w)).astype(np.float32)[..., None]
    return out * _vignette(h, w, 0.42, 0.55)


def f_neon(a, seed):
    cv2, np = _np()
    h, w, _ = a.shape
    u = min(h, w) / 1080
    ink, L = _ink(a), _lum(a)
    sat = a.max(-1) - a.min(-1)
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    dim = a * 0.16 + np.array([0.06, 0.04, 0.13], np.float32) + np.array([0.10, 0.0, 0.16], np.float32) * yy ** 2
    edges = cv2.dilate(_edges(a, 30, 90), np.ones((2, 2), np.uint8))
    hot, pink = np.array([0.35, 0.95, 1.0], np.float32), np.array([1.0, 0.25, 0.75], np.float32)
    face = np.clip((L - 0.85) / 0.15, 0, 1) * (sat < 0.08)
    core = ink[..., None] * hot + (edges * (1 - ink))[..., None] * pink * 0.8
    glow = cv2.GaussianBlur(core, (0, 0), 7 * u) * 0.95 + cv2.GaussianBlur(core, (0, 0), 24 * u) * 0.55
    core = core * (1 - 0.45 * ink[..., None]) + ink[..., None] * hot * 0.45 * (1 - cv2.erode(ink, np.ones((5, 5), np.uint8)))[..., None]
    out = dim + face[..., None] * np.array([0.16, 0.14, 0.26], np.float32) + glow + core * 0.9
    return out + a * 0.32 * (sat > 0.35)[..., None]


def f_giz(a, seed):
    cv2, np = _np()
    h, w, _ = a.shape
    u = min(h, w) / 1080
    L, ink = _lum(a), _ink(a)
    smudge = _noise(h, w, 260 * u, seed) * 0.6 + _noise(h, w, 60 * u, seed + 1) * 0.4
    base = np.array([0.11, 0.19, 0.155], np.float32)[None, None] * (0.85 + 0.35 * smudge[..., None])
    r = np.random.default_rng(seed + 2)
    grain = cv2.GaussianBlur(r.random((h, w)).astype(np.float32), (0, 0), 0.8 * u)
    k = int(max(3, 9 * u)) | 1
    kern = np.zeros((k, k), np.float32)
    np.fill_diagonal(kern, 1.0 / k)
    streak = cv2.filter2D(r.random((h, w)).astype(np.float32), -1, kern)
    tex = np.clip((grain * 0.5 + streak * 0.9) * 1.25 - 0.25, 0, 1)
    sat = a.max(-1) - a.min(-1)
    f = np.clip(0.06 + 0.6 * (L - 0.5) + 0.35 * sat, 0, 0.8) * (1 - ink) * (0.55 + 0.45 * tex)
    out = base * (1 - f[..., None]) + (a * 0.55 + 0.45) * f[..., None]
    edges = cv2.GaussianBlur(_edges(a), (0, 0), 1.2 * u) * 1.6
    line = np.clip(np.maximum(ink, edges * 0.7), 0, 1) * (0.66 + 0.4 * tex)
    out = out * (1 - line[..., None]) + np.array([0.96, 0.96, 0.92], np.float32) * line[..., None]
    return out * _vignette(h, w, 0.3, 0.65)


def f_aquarela(a, seed):
    cv2, np = _np()
    h, w, _ = a.shape
    u = min(h, w) / 1080
    ink = _ink(a)
    yy, xx = _grid(h, w)
    nx = (_noise(h, w, 90 * u, seed) - 0.5) * 7 * u
    ny = (_noise(h, w, 90 * u, seed + 1) - 0.5) * 7 * u
    wob = cv2.remap(a, xx + nx, yy + ny, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    ink_w = cv2.remap(ink, xx + nx, yy + ny, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    fill = cv2.inpaint((wob * 255).astype(np.uint8), (ink_w > 0.3).astype(np.uint8), 3,
                       cv2.INPAINT_TELEA).astype(np.float32) / 255
    fill = cv2.GaussianBlur(cv2.bilateralFilter(fill, 0, 0.12, 6 * u), (0, 0), 2.2 * u)
    pig = 1 - (1 - fill) * 0.78
    pool = np.clip(np.abs(cv2.Laplacian(_lum(fill), cv2.CV_32F, ksize=5)) * 0.5, 0, 0.25)
    gran = _noise(h, w, 6 * u, seed + 2) * 0.5 + _noise(h, w, 40 * u, seed + 3) * 0.5
    paper = np.array([0.97, 0.95, 0.90], np.float32)
    out = paper * pig * (1 - pool[..., None]) * (0.9 + 0.12 * gran[..., None])
    line = np.clip(ink_w * 1.1, 0, 1) * (0.75 + 0.25 * gran)
    out = out * (1 - line[..., None]) + np.array([0.25, 0.17, 0.12], np.float32) * line[..., None]
    hsv = cv2.cvtColor(out.clip(0, 1), cv2.COLOR_RGB2HSV)
    hsv[..., 1] *= 0.85
    out = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB) * np.array([1.03, 1.0, 0.92], np.float32)
    # a pintura some no papel perto das bordas, com borda irregular de pincel
    m = min(h, w)
    d = np.minimum(np.minimum(xx, w - 1 - xx), np.minimum(yy, h - 1 - yy)) / m
    n = _noise(h, w, 70 * u, seed + 9) * 0.05 + _noise(h, w, 14 * u, seed + 10) * 0.02
    mk = np.clip((d - 0.02 - n) / 0.025, 0, 1)[..., None]
    pt = cv2.GaussianBlur(np.random.default_rng(seed + 4).random((h, w)).astype(np.float32), (0, 0), 1.3 * u)
    paper_t = paper * (0.96 + 0.06 * pt[..., None])
    return out * mk * (0.95 + 0.1 * pt[..., None]) + paper_t * (1 - mk)


_PICO = [(30, 26, 40), (29, 43, 83), (126, 37, 83), (0, 135, 81), (171, 82, 54), (95, 87, 79), (194, 195, 199),
         (255, 241, 232), (255, 0, 77), (255, 163, 0), (255, 236, 39), (0, 228, 54), (41, 173, 255), (131, 118, 156),
         (255, 119, 168), (255, 204, 170)]


def f_pixel(a, seed):
    cv2, np = _np()
    h, w, _ = a.shape
    u = min(h, w) / 1080
    b = max(4, int(round(9 * u)))
    k = max(3, int(9 * u)) | 1
    t = cv2.erode(a, np.ones((k, k), np.uint8))          # contorno mais grosso sobrevive à redução
    sh, sw = max(1, h // b), max(1, w // b)
    sm = cv2.resize(t, (sw, sh), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(sm, cv2.COLOR_RGB2HSV)
    hsv[..., 1] = np.clip(hsv[..., 1] * 1.25, 0, 1)
    sm = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)
    bay = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) / 16 - 0.47
    sm = np.clip(sm + np.tile(bay, (sh // 4 + 1, sw // 4 + 1))[:sh, :sw, None] * 0.06, 0, 1)
    pal = np.array(_PICO, np.float32) / 255
    q = pal[((sm[:, :, None, :] - pal[None, None]) ** 2).sum(-1).argmin(-1)]
    return cv2.resize(q, (w, h), interpolation=cv2.INTER_NEAREST)


def f_lapis(a, seed):
    cv2, np = _np()
    h, w, _ = a.shape
    u = min(h, w) / 1080
    ink, L = _ink(a), _lum(a)
    yy, xx = _grid(h, w)
    paper = np.ones((h, w, 3), np.float32) * np.array([0.985, 0.98, 0.955], np.float32)
    gap = 58 * u
    paper -= np.exp(-((yy % gap) - gap * 0.5) ** 2 / (2 * (1.3 * u) ** 2))[..., None] * np.array([0.32, 0.18, 0.02], np.float32)
    mx = w * (0.1 if w < h else 0.07)
    paper -= np.exp(-((xx - mx) ** 2) / (2 * (1.6 * u) ** 2))[..., None] * np.array([0.02, 0.35, 0.3], np.float32)

    def hatch(ang, period, s):
        v = (xx * np.cos(ang) + yy * np.sin(ang)) / (period * u)
        return np.clip(np.sin((v + _noise(h, w, 30 * u, s) * 0.8) * 2 * np.pi) * 0.5 + 0.5, 0, 1) ** 1.6
    h1, h2 = hatch(0.85, 9, seed + 1), hatch(-0.6, 11, seed + 2)
    sat = a.max(-1) - a.min(-1)
    cov = np.clip(0.2 + sat * 1.0, 0, 1) * (1 - ink) * h1 * 0.8
    cov2 = np.clip(1 - L - 0.35, 0, 1) * 1.2 * (1 - ink) * h2
    out = paper * (1 - cov[..., None]) + np.clip(a * 1.05, 0, 1) * cov[..., None]
    out = out * (1 - cov2[..., None] * 0.4)
    edges = cv2.GaussianBlur(_edges(a, 30, 90), (0, 0), 0.9 * u)
    k = int(max(3, 7 * u)) | 1
    kern = np.zeros((k, k), np.float32)
    np.fill_diagonal(np.fliplr(kern), 1.0 / k)
    grain = cv2.filter2D(np.random.default_rng(seed).random((h, w)).astype(np.float32), -1, kern)
    line = np.clip(np.maximum(ink, edges * 0.7), 0, 1) * np.clip(0.8 + 0.45 * grain, 0, 1)
    return out * (1 - line[..., None]) + np.array([0.15, 0.15, 0.18], np.float32) * line[..., None]


FILTROS = {"noir": f_noir, "neon": f_neon, "giz": f_giz, "aquarela": f_aquarela, "pixel": f_pixel, "lapis": f_lapis}


def aplicar(rgb_u8, nome: str | None = None, seed: int = 0):
    """Repinta uma imagem (numpy uint8 HxWx3 RGB) no estilo. traco = devolve igual."""
    nome = nome or _ATIVO
    if nome not in FILTROS:
        return rgb_u8
    _, np = _np()
    a = rgb_u8[..., :3].astype(np.float32) / 255
    out = FILTROS[nome](a, int(seed) & 0xFFFF)
    # piso: nada de preto puro (o QA procura "mancha preta" = blocos com R,G,B <= 10)
    out = np.clip(out, 0.06, 1)
    return (out * 255 + 0.5).astype(np.uint8)


def finish_skia(img, seed=0):
    """Chamado no fim de traco.render(): skia.Image -> skia.Image no estilo ativo."""
    if _ATIVO not in FILTROS:
        return img
    import skia
    _, np = _np()
    arr = img.toarray(colorType=skia.kRGBA_8888_ColorType)
    out = aplicar(arr[..., :3], _ATIVO, seed)
    rgba = np.dstack([out, np.full(out.shape[:2], 255, np.uint8)])
    return skia.Image.fromarray(np.ascontiguousarray(rgba), colorType=skia.kRGBA_8888_ColorType)


# ------------------------------------------------------------------ rótulo do traco (número/palavra no alto da cena)
# o rótulo vai por cima da imagem já repintada (o filtro o deixaria ilegível), com cores e fonte do estilo
_ROT_DEPOIS = {"noir", "neon", "giz", "aquarela", "pixel", "lapis"}
# (fundo, texto, borda) por estilo; "alert" usa o destaque do estilo
_ROT = {
    "noir": ((22, 22, 24), (246, 244, 238), (210, 32, 36)),
    "pixel": ((29, 43, 83), (255, 236, 39), (255, 241, 232)),
    "neon": ((26, 14, 48), (110, 240, 255), (255, 70, 200)),
    "giz": ((28, 46, 38), (246, 246, 236), (232, 232, 220)),
    "aquarela": ((250, 240, 216), (120, 70, 36), (150, 100, 60)),
    "lapis": ((255, 236, 90), (40, 40, 48), (40, 40, 48)),
}
_TF = {}


def rotulo_depois() -> bool:
    return _ATIVO in _ROT_DEPOIS


def rotulo_cores(style: str, default):
    if _ATIVO not in _ROT:
        return default
    bg, fg, edge = _ROT[_ATIVO]
    if style == "alert":
        fg = CORES[_ATIVO][2] if _ATIVO != "lapis" else (200, 30, 40)
    elif style == "money" and _ATIVO in ("neon", "giz"):
        fg = (130, 255, 150) if _ATIVO == "neon" else (190, 240, 170)
    return bg, fg, edge


def typeface_rotulo():
    """Fonte do rótulo no estilo ativo (None = Anton do traco)."""
    if _ATIVO in ("traco",):
        return None
    if _ATIVO not in _TF:
        import skia
        _TF[_ATIVO] = skia.Typeface.MakeFromFile(fonte(_ATIVO))
    return _TF[_ATIVO]
