"""Capa de vídeo longo feita para clique (CTR): close ENORME do protagonista + painel de cor chapada com 2 a 4
palavras gigantes. Estrutura copiada do que funciona em canais de histórias animadas (rosto grande com emoção,
pouco texto, contraste alto), nunca arte de ninguém: a ilustração é sempre a do próprio vídeo.

A cabeça do boneco é achada pelos traços escuros (coluna com mais traço + traço mais alto nessa faixa), então
funciona com qualquer estilo do motor traco. Variações (cor, lado, fonte) servem ao rodízio de 3 dias."""
from __future__ import annotations
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

W, H = 1280, 720
CORES = [((255, 214, 0), (15, 15, 15)), ((230, 30, 45), (255, 255, 255)), ((20, 20, 20), (255, 214, 0)),
         ((0, 200, 255), (10, 10, 10)), ((255, 255, 255), (220, 20, 40)), ((40, 220, 90), (10, 10, 10)),
         ((255, 120, 0), (255, 255, 255))]


def achar_cabeca(im: Image.Image) -> tuple[int, int]:
    g = np.asarray(im.convert("L").resize((320, 180)), dtype=np.int16)
    esc = g < 60
    esc[-8:, :] = False                           # ignora a borda de baixo (texto antigo, chão)
    col = np.convolve(esc.sum(0).astype(float), np.ones(15) / 15, mode="same")
    cx = int(col.argmax())
    faixa = esc[:, max(0, cx - 20):cx + 20]
    linhas = np.where(faixa.sum(1) > 0)[0]
    return cx * 4, (int(linhas[0]) * 4 if len(linhas) else 80)


def close(im: Image.Image, alvo_w: int, alvo_h: int, zoom: float = 1.6) -> Image.Image:
    cx, top = achar_cabeca(im)
    ch = int(H / zoom)
    cw = min(W, int(ch * alvo_w / alvo_h))
    x0 = min(max(0, cx - cw // 2), W - cw)
    y0 = min(max(0, top - int(ch * 0.10)), H - ch)
    c = im.crop((x0, y0, x0 + cw, y0 + ch)).resize((alvo_w, alvo_h), Image.LANCZOS)
    return ImageEnhance.Color(ImageEnhance.Contrast(c).enhance(1.25)).enhance(1.35)


def compor(base: Path, texto: str, out: Path, fonte: Path, variante: int = 0) -> Path:
    """variante: 0..6 muda cor do painel e lado (par = texto à esquerda)."""
    cor, tinta = CORES[variante % len(CORES)]
    esquerda = variante % 2 == 0
    im = Image.open(base).convert("RGB").resize((W, H))
    pw = 560                                       # largura do painel de texto
    cap = Image.new("RGB", (W, H), cor)
    foto = close(im, W - pw + 40, H)
    cap.paste(foto, (pw - 40, 0) if esquerda else (0, 0))
    d = ImageDraw.Draw(cap)
    if esquerda:
        d.polygon([(pw - 40, 0), (pw + 30, 0), (pw - 40, H)], fill=cor)
        x_txt = 40
    else:
        d.polygon([(W - pw + 40, 0), (W - pw - 30, H), (W - pw + 40, H)], fill=cor)
        x_txt = W - pw + 40
    palavras = (texto or "").upper().split()[:4]
    linhas = [" ".join(palavras[:2]), " ".join(palavras[2:])] if len(palavras) > 2 else palavras
    linhas = [l for l in linhas if l]
    size = 210
    while size > 60:
        f = ImageFont.truetype(str(fonte), size)
        if all(d.textlength(l, font=f) <= pw - 80 for l in linhas) and size * 1.05 * len(linhas) <= H - 140:
            break
        size -= 6
    f = ImageFont.truetype(str(fonte), size)
    y = (H - int(size * 1.05) * len(linhas)) // 2
    for l in linhas:
        d.text((x_txt, y), l, font=f, fill=tinta, stroke_width=max(2, size // 40), stroke_fill=tinta)
        y += int(size * 1.05)
    d.rectangle([0, 0, W - 1, H - 1], outline=(10, 10, 10), width=10)
    cap.save(out, quality=92)
    return out
