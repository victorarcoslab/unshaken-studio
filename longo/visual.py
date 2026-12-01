"""Motor visual plugável do vídeo longo: uma imagem parada 16:9 por beat.

Contrato (qualquer motor novo implementa o mesmo e é escolhido por longo/modo.json "motor"):
    NAME                       nome do motor (tem de estar em modo.json "motores_aprovados" para publicar)
    DRAWS_LABELS               True se o motor já desenha o número/rótulo do beat na própria imagem
    prepare(ctx)               chamado uma vez por vídeo; ctx = {"script", "dir", "size"}
    render_still(beat, ctx, out_path)   grava um JPG 1920x1080; beat = {"say", "scene", "label", "index",
                                        "chapter", "chapter_title"}; personagens em ctx["script"]["characters"]

O motor "cartao" abaixo é só um substituto para testar a montagem (cartão com o texto da cena). Ele NÃO está
aprovado para ir ao ar: o visual definitivo (ilustrações paradas com bonecos palito) entra aqui como outro motor.
"""
from __future__ import annotations
import importlib, json, textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
_MOTOR = json.loads((HERE / "modo.json").read_text()).get("motor", "cartao")

if _MOTOR != "cartao":
    _m = importlib.import_module("motor_" + _MOTOR)          # longo/motor_<nome>.py
    NAME, DRAWS_LABELS = _m.NAME, getattr(_m, "DRAWS_LABELS", False)
    prepare, render_still = _m.prepare, _m.render_still
    if hasattr(_m, "render_thumb"):
        render_thumb = _m.render_thumb
else:
    NAME, DRAWS_LABELS = "cartao", False
    PALETTE = [(255, 244, 214), (222, 240, 255), (226, 247, 228), (255, 228, 225), (238, 230, 255), (255, 236, 200)]

    def prepare(ctx):
        pass

    def render_still(beat, ctx, out_path):
        from PIL import Image, ImageDraw, ImageFont
        w, h = 1920, 1080
        im = Image.new("RGB", (w, h), PALETTE[beat["chapter"] % len(PALETTE)])
        d = ImageDraw.Draw(im)
        f = ImageFont.truetype(str(HERE / "fonts" / "Montserrat-ExtraBold.ttf"), 54)
        small = ImageFont.truetype(str(HERE / "fonts" / "Montserrat-ExtraBold.ttf"), 30)
        d.text((80, 60), f"RASCUNHO {beat['index'] + 1:03d} · {beat.get('chapter_title', '')}", font=small, fill=(120, 120, 120))
        y = 300
        for line in textwrap.wrap(beat["scene"], 48)[:6]:
            d.text((160, y), line, font=f, fill=(40, 40, 40)); y += 78
        im.save(out_path, quality=90)
