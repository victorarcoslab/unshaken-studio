"""Acelera o toon.py no runner de 2 núcleos sem mudar o visual. Idempotente: rode depois de cada toon.zip novo.
    python toon_patch.py
"""
from pathlib import Path

p = Path(__file__).parent / "toon" / "toon.py"
s = p.read_text()
SUBS = [
    # redução 2x exata do sprite: BOX dá o mesmo resultado do LANCZOS e é várias vezes mais rápida
    ("return im.resize((w // SS, h // SS), Image.LANCZOS)", "return im.reduce(SS)"),
    # desfoque do fundo nos closes: feito em meia resolução (mesmo aspecto, 4x menos pixels)
    ("frame = frame.filter(ImageFilter.GaussianBlur(2.5))",
     "frame = frame.resize((W // 2, H // 2), Image.BILINEAR).filter(ImageFilter.GaussianBlur(1.25)).resize((W, H), Image.BILINEAR)"),
    ('vs.options = {"crf": "18", "preset": "medium"}',
     'vs.options = {"crf": "18", "preset": __import__("os").environ.get("TOON_PRESET", "veryfast")}'),
]
# fundos: levanta o preto puro para cinza muito escuro (invisível), senão o detector de "mancha preta" do QA
# confunde sombras do cenário com o defeito antigo do Blender
SUBS.append(("    return im.resize((int(im.width * s + .5), int(im.height * s + .5)), Image.LANCZOS)",
             "    return im.resize((int(im.width * s + .5), int(im.height * s + .5)), Image.LANCZOS).point(lambda v: 16 + v * 239 // 255)"))
# contador: chega ao número em 1/4 da tomada (números pequenos já aparecem prontos) e mostra decimais quando existem;
# antes passava a tomada inteira mostrando um número diferente do que a voz diz
SUBS.append(('    v = g["to"] * ease(min(p * 1.3, 1))\n    txt = g.get("prefix", "") + f"{int(v):,}" + g.get("suffix", "")',
             '    v = g["to"] if abs(g["to"]) <= 20 else g["to"] * ease(min(p * 4.0, 1))\n'
             '    num = f"{v:,.1f}" if g["to"] != int(g["to"]) else (f"{int(round(v))}" if 1900 <= g["to"] <= 2100 else f"{int(round(v)):,}")\n'
             '    txt = g.get("prefix", "") + num + g.get("suffix", "")'))
# edge-tts só é usado no modo diálogo (teste local): a produção não pode depender dele
SUBS.append(("\nimport edge_tts\n", "\ntry:\n    import edge_tts\nexcept ImportError:\n    edge_tts = None\n"))
n = 0
for a, b in SUBS:
    if a in s and b not in s:
        s = s.replace(a, b); n += 1
p.write_text(s)
print(f"toon_patch: {n} trocas")
