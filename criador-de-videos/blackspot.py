"""Detecta a "mancha preta" das cenas do Blender: um bloco grande de preto puro (0-14 em RGB).

Causa (achada em 2026-11-28): dois objetos da cena no mesmo lugar (faces coplanares, ex. duas casas, dois gráficos
ou cartões lado a lado na mesma profundidade). No Cycles o raio de sombra sai de dentro do outro objeto e a face
fica 100% preta. O blender_scene.py agora separa os objetos; este detector é a rede de segurança, usado pelo
provedor Blender (re-renderiza a cena) e pela Qualidade (reprova o vídeo).

  python blackspot.py imagem.png ...     imprime a fração do quadro tomada pelo maior bloco preto
"""
from __future__ import annotations
import sys
from collections import deque

import numpy as np
from PIL import Image

DARK = 14            # máx. de R, G e B para contar como "preto puro"
GRID = (135, 240)    # o quadro é reduzido para esta grade antes de procurar
LIMIT = 0.008        # maior bloco preto contínuo > 0,8% do quadro = mancha (calibrado nos vídeos de 27/11 a 01/12)


def largest_black_blob(img: Image.Image) -> float:
    """Fração do quadro ocupada pelo maior bloco contínuo de preto puro (0..1)."""
    small = img.convert("RGB").resize(GRID, Image.BOX)
    a = np.asarray(small)
    mask = a.max(axis=2) <= DARK
    h, w = mask.shape
    seen = np.zeros_like(mask)
    best = 0
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        n = 0
        q = deque([(y0, x0)])
        seen[y0, x0] = True
        while q:
            y, x = q.popleft()
            n += 1
            for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= yy < h and 0 <= xx < w and mask[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True
                    q.append((yy, xx))
        best = max(best, n)
    return best / float(h * w)


def has_black_spot(img: Image.Image, limit: float = LIMIT) -> bool:
    return largest_black_blob(img) > limit


if __name__ == "__main__":
    for p in sys.argv[1:]:
        f = largest_black_blob(Image.open(p))
        print(f"{p}: {f:.3%}" + ("  MANCHA" if f > LIMIT else ""))
