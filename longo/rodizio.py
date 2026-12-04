"""Rodízio a cada 3 dias do vídeo longo (pedido do dono em 2026-12-03): estilo visual do vídeo, legendas e capa.

- Estilo do vídeo: traco/estilos.py decide pela data do vídeo (blocos de 3 dias, cada canal num ponto da lista).
  O estilo escolhido fica em data/<dia>/estilo.json; um vídeo que já tinha imagens antes do rodízio fica no traco.
- Capa: a cada bloco de 3 dias entra um DESENHO de capa novo (layout + fonte + estilo da ilustração), diferente do
  anterior. `python longo/longo.py capas` troca a capa de todos os vídeos já publicados para o desenho do bloco
  atual (50 unidades da cota do YouTube por capa; cada vídeo troca no máximo uma vez por bloco).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _p in (HERE, HERE.parent / "criador-de-videos"):       # traco fica em longo/traco ou criador-de-videos/traco
    if (_p / "traco" / "estilos.py").exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from traco import estilos  # noqa: E402

CANAL = json.loads((HERE / "canal.json").read_text()).get("rodizio", "c1")   # chave do canal no rodízio


def fontfile(estilo: str) -> str:
    return estilos.fonte(estilo)


def estilo_do_video(day: str, d: Path, m: Path) -> str:
    """Estilo do vídeo do dia `day` (fixo depois de escolhido)."""
    f = d / "estilo.json"
    if f.exists():
        try:
            return json.loads(f.read_text())["estilo"]
        except Exception:  # noqa: BLE001
            pass
    old = (m / "stills").exists() and any((m / "stills").glob("*.jpg"))
    nome = "traco" if old else estilos.do_dia(day, CANAL)
    d.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"estilo": nome}))
    return nome


# ------------------------------------------------------------------ legendas (ASS horizontal 1920x1080)
def _ass(c, a=0):
    return "&H%02X%02X%02X%02X" % (a, c[2], c[1], c[0])


def ass_styles(estilo: str) -> str:
    """As três linhas Style (Cap, Chap, Lab) do vídeo longo no estilo."""
    if estilo == "traco":
        return ("Style: Cap,Montserrat ExtraBold,66,&H00FFFFFF,&H00FFFFFF,&H00101010,&H96000000,0,0,0,0,100,100,0,0,1,5,2,2,120,120,70,1\n"
                "Style: Chap,Anton,54,&H0030D5FF,&H00FFFFFF,&H00101010,&H96000000,0,0,0,0,100,100,1,0,1,4,2,7,70,70,60,1\n"
                "Style: Lab,Anton,96,&H0030D5FF,&H00FFFFFF,&H00101010,&H96000000,0,0,0,0,100,100,1,0,1,6,3,9,90,90,70,1")
    fam = estilos.FONTE[estilo][1]
    txt, edge, acc = estilos.CORES[estilo]
    size = {"pixel": 44, "noir": 58, "neon": 58, "giz": 66, "aquarela": 68, "lapis": 60}[estilo]
    box = estilo in ("noir", "lapis")                      # texto em caixa (máquina de escrever / marca-texto)
    bs, out = (3, 10) if box else (1, 5)
    back = edge if box else (0, 0, 0)
    return (f"Style: Cap,{fam},{size},{_ass(txt)},{_ass(txt)},{_ass(edge)},{_ass(back, 0 if box else 0x96)},0,0,0,0,100,100,0,0,{bs},{out},2,2,120,120,70,1\n"
            f"Style: Chap,{fam},{int(size * 0.82)},{_ass(acc)},{_ass(acc)},{_ass(edge)},{_ass(back, 0 if box else 0x96)},0,0,0,0,100,100,1,0,{bs},{max(3, out - 1)},2,7,70,70,60,1\n"
            f"Style: Lab,{fam},{int(size * 1.4)},{_ass(acc)},{_ass(acc)},{_ass(edge)},{_ass(back, 0 if box else 0x96)},0,0,0,0,100,100,1,0,{bs},{out + 1},3,9,90,90,70,1")


# ------------------------------------------------------------------ capas
# desenho = (layout, estilo da ilustração). Um desenho novo a cada 3 dias, sempre diferente do anterior.
LAYOUTS = ["tarja", "painel", "caixas", "manchete", "neon", "circulo", "classico"]
OFF_CAPA = {"c1": 1, "c2": 4}


def desenho_capa(day: str | None = None) -> dict:
    """Desenho de capa do bloco de 3 dias de `day` (padrão: hoje, UTC)."""
    import datetime as dt
    day = day or dt.datetime.now(dt.timezone.utc).date().isoformat()
    b = estilos.bloco(day) + OFF_CAPA.get(CANAL, 0)
    lay = LAYOUTS[b % len(LAYOUTS)]
    vis = estilos.ORDEM[(b * 3 + 1 + b // 7) % len(estilos.ORDEM)]   # não segue o do vídeo; combinação só repete em ~5 meses
    if lay == "neon":
        vis = "neon"
    elif vis == "neon":                                    # o neon fica só com o layout neon
        vis = "noir"
    return {"chave": f"{estilos.bloco(day)}:{lay}:{vis}", "layout": lay, "estilo": vis}


def _font(estilo, size):
    from PIL import ImageFont
    return ImageFont.truetype(fontfile(estilo), size)


def _fit(dr, text, estilo, maxw, top, bottom):
    size = top
    while size > bottom:
        f = _font(estilo, size)
        if dr.textlength(text, font=f) <= maxw:
            return f, size
        size -= 4
    return _font(estilo, bottom), bottom


def _wrap2(dr, text, estilo, maxw, top=170, bottom=56):
    """Texto em 1 ou 2 linhas, o maior possível."""
    words = text.split()
    best = None
    for k in range(1, len(words) + 1):
        lines = [" ".join(words[:k]), " ".join(words[k:])] if k < len(words) else [text]
        lines = [x for x in lines if x]
        size = top
        while size > bottom and max(dr.textlength(x, font=_font(estilo, size)) for x in lines) > maxw:
            size -= 4
        score = size * (1.0 if len(lines) == 1 else 0.93)
        if best is None or score > best[0]:
            best = (score, lines, size)
    return best[1], _font(estilo, best[2]), best[2]


def compor_capa(base_jpg: Path, text: str, des: dict, out: Path) -> Path:
    """Capa 1280x720: ilustração base (já no estilo do desenho) + texto no layout do desenho."""
    from PIL import Image, ImageDraw, ImageFilter, ImageEnhance
    W, H = 1280, 720
    im = Image.open(base_jpg).convert("RGB").resize((W, H))
    lay, est = des["layout"], des["estilo"]
    text = (text or "").upper().strip()
    txt_c, edge_c, acc_c = estilos.CORES.get(est, estilos.CORES["traco"])
    fest = est
    if lay == "classico":
        im = ImageEnhance.Color(im).enhance(1.15)
        dr = ImageDraw.Draw(im)
        if text:
            f, size = _fit(dr, text, "traco", W * 0.62, 150, 60)
            dr.text((60, H - size - 80), text, font=f, fill=(255, 213, 48), stroke_width=max(8, size // 12), stroke_fill=(16, 16, 16))
    elif lay == "tarja":                                   # faixa preta embaixo, texto branco enorme, palavra final em destaque
        dr = ImageDraw.Draw(im)
        bh = int(H * 0.34)
        dr.rectangle([0, H - bh, W, H], fill=(14, 14, 16))
        dr.rectangle([0, H - bh, W, H - bh + 12], fill=acc_c if est != "traco" else (255, 213, 48))
        if text:
            f, size = _fit(dr, text, fest, W - 120, 160, 50)
            words = text.split()
            x = (W - dr.textlength(text, font=f)) / 2
            y = H - bh / 2 - size * 0.62
            head = " ".join(words[:-1]) + (" " if len(words) > 1 else "")
            dr.text((x, y), head, font=f, fill=(255, 255, 255))
            dr.text((x + dr.textlength(head, font=f), y), words[-1], font=f, fill=acc_c if est != "traco" else (255, 213, 48))
    elif lay == "painel":                                  # painel de cor sólida à esquerda, texto empilhado
        pw = int(W * 0.46)
        panel = Image.new("RGB", (pw, H), edge_c if sum(edge_c) < 300 else (24, 24, 30))
        im.paste(panel, (0, 0))
        dr = ImageDraw.Draw(im)
        dr.polygon([(pw, 0), (pw + 46, 0), (pw, H)], fill=panel.getpixel((0, 0)))
        if text:
            words, lines = text.split(), []
            per = max(1, (len(words) + 2) // 3)
            for i in range(0, len(words), per):
                lines.append(" ".join(words[i:i + per]))
            size = 150
            while size > 44 and max(dr.textlength(x, font=_font(fest, size)) for x in lines) > pw - 90:
                size -= 4
            f = _font(fest, size)
            y = (H - len(lines) * size * 1.12) / 2
            for i, ln in enumerate(lines):
                dr.text((50, y + i * size * 1.12), ln, font=f, fill=acc_c if i == len(lines) - 1 else txt_c if sum(txt_c) > 300 else (255, 255, 255))
    elif lay == "caixas":                                  # moldura branca grossa + texto em caixas vermelhas inclinadas
        dr = ImageDraw.Draw(im)
        if text:
            lines, f, size = _wrap2(dr, text, fest, W * 0.6, 120, 44)
            y = 60
            for ln in lines:
                tw = dr.textlength(ln, font=f)
                box = Image.new("RGBA", (int(tw + 60), int(size * 1.35)), (220, 30, 40, 255))
                bd = ImageDraw.Draw(box)
                bd.text((30, size * 0.12), ln, font=f, fill=(255, 255, 255))
                box = box.rotate(3, expand=True, resample=Image.BICUBIC)
                im.paste(box, (50, int(y)), box)
                y += size * 1.45
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, W - 1, H - 1], outline=(255, 255, 255), width=22)
    elif lay == "manchete":                                # cara de jornal: faixa clara no alto com manchete
        im = ImageEnhance.Contrast(im).enhance(1.1)
        dr = ImageDraw.Draw(im)
        bh = int(H * 0.3)
        dr.rectangle([0, 0, W, bh], fill=(242, 238, 226))
        dr.line([(30, bh - 16), (W - 30, bh - 16)], fill=(20, 20, 20), width=4)
        dr.line([(30, 22), (W - 30, 22)], fill=(20, 20, 20), width=2)
        if text:
            f, size = _fit(dr, text, "noir", W - 100, 120, 40)
            dr.text(((W - dr.textlength(text, font=f)) / 2, bh / 2 - size * 0.6), text, font=f, fill=(20, 20, 20))
    elif lay == "neon":                                    # texto que brilha sobre um degradê escuro
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        for x in range(int(W * 0.6)):
            od.line([(x, 0), (x, H)], fill=(10, 6, 30, int(220 * (1 - x / (W * 0.6)))))
        im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
        if text:
            dr = ImageDraw.Draw(im)
            lines, f, size = _wrap2(dr, text, "neon", W * 0.55, 120, 44)
            glow = Image.new("RGB", (W, H), (0, 0, 0))
            gd = ImageDraw.Draw(glow)
            y0 = (H - len(lines) * size * 1.2) / 2
            for i, ln in enumerate(lines):
                gd.text((60, y0 + i * size * 1.2), ln, font=f, fill=(255, 60, 200), stroke_width=6, stroke_fill=(255, 60, 200))
            glow = glow.filter(ImageFilter.GaussianBlur(14))
            from PIL import ImageChops
            im = ImageChops.add(im, glow)
            dr = ImageDraw.Draw(im)
            for i, ln in enumerate(lines):
                dr.text((60, y0 + i * size * 1.2), ln, font=f, fill=(255, 255, 255), stroke_width=3, stroke_fill=(255, 80, 210))
    elif lay == "circulo":                                 # anel vermelho em volta do personagem + seta + texto
        dr = ImageDraw.Draw(im)
        cx, cy, r = int(W * 0.7), int(H * 0.42), int(H * 0.36)
        for k in range(14):
            dr.ellipse([cx - r - k, cy - r - k, cx + r + k, cy + r + k], outline=(235, 30, 40))
        dr.line([(W * 0.42, H * 0.2), (cx - r - 20, cy - r * 0.2)], fill=(235, 30, 40), width=16)
        ax, ay = cx - r - 20, cy - r * 0.2
        dr.polygon([(ax + 10, ay + 6), (ax - 44, ay - 20), (ax - 30, ay + 34)], fill=(235, 30, 40))
        if text:
            lines, f, size = _wrap2(dr, text, fest, W * 0.42, 120, 44)
            y = H - len(lines) * size * 1.15 - 50
            for ln in lines:
                dr.text((50, y), ln, font=f, fill=(255, 255, 255), stroke_width=max(6, size // 12), stroke_fill=(10, 10, 10))
                y += size * 1.15
    im.save(out, quality=92)
    return out


# fontes legíveis em letra gigante para a capa de clique (capa_ctr): uma por bloco, junto com a cor
_FONTES_CTR = ["Anton-Regular.ttf", "PermanentMarker-Regular.ttf", "Chewy-Regular.ttf", "Audiowide-Regular.ttf",
               "SpecialElite-Regular.ttf", "CabinSketch-Bold.ttf", "Anton-Regular.ttf"]


def variante_ctr(n_cores: int, day: str | None = None) -> tuple[int, Path]:
    """(variante de cor, arquivo de fonte) do bloco: consecutivos nunca repetem a cor nem a fonte."""
    import datetime as dt
    day = day or dt.datetime.now(dt.timezone.utc).date().isoformat()
    b = estilos.bloco(day) + OFF_CAPA.get(CANAL, 0)
    f = _FONTES_CTR[(b * 2) % len(_FONTES_CTR)]
    return b % n_cores, HERE / "fonts" / f
