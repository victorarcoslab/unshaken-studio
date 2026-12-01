"""Imagens provisórias desenhadas localmente (grátis), só para testar montagem, ritmo, câmera e legendas.

Imita a composição da referência (cenário com perspectiva, luz entrando, personagem cartoon de cabeça
redonda branca e corpo em cápsula), mas NÃO é a qualidade final: o texto da cena aparece pequeno no topo
para conferir o que o gerador de imagens vai receber.
"""
from __future__ import annotations
import random
import textwrap
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import config as C
from style import PALETTE

SCENES = [  # (parede, rodapé, chão, luz)
    ("wall_white", "cell_blue", "floor_maroon", (255, 240, 200)),
    ("night_navy", "night_navy", "floor_maroon", (255, 200, 120)),
    ("sky", "sand", "sand", (255, 250, 220)),
    ("wall_white", "vault_gold", "night_navy", (255, 230, 160)),
]
BODY_COLORS = [(236, 140, 50), (90, 130, 200), (120, 170, 110), (200, 90, 110), (150, 120, 200)]


class PlaceholderProvider:
    name = "placeholder"

    def generate(self, prompt: str, seed: int = 0, meta: dict | None = None) -> Image.Image:
        meta = meta or {}
        rng = random.Random(seed)
        W, H = 1080, 1620   # 2:3, igual ao gerador real
        S = 2               # supersampling para bordas suaves
        im = Image.new("RGB", (W * S, H * S))
        d = ImageDraw.Draw(im)
        wall, base, floor, light = SCENES[meta.get("beat", seed) % len(SCENES)]
        wall, base, floor = PALETTE[wall], PALETTE[base], PALETTE[floor]
        horizon = int(H * S * rng.uniform(0.52, 0.62))
        for y in range(horizon):   # parede com gradiente vertical
            t = y / horizon
            d.line([(0, y), (W * S, y)], fill=tuple(int(c * (0.86 + 0.14 * t)) for c in wall))
        d.rectangle([0, int(horizon * 0.78), W * S, horizon], fill=base)
        vx = int(W * S * rng.uniform(0.3, 0.7))
        for y in range(horizon, H * S):  # chão em perspectiva
            t = (y - horizon) / (H * S - horizon)
            d.line([(0, y), (W * S, y)], fill=tuple(int(c * (0.75 + 0.35 * t)) for c in floor))
        for k in range(-6, 7):   # linhas de fuga do chão
            d.line([(vx, horizon), (vx + k * W * S // 3, H * S)], fill=tuple(int(c * 0.85) for c in floor), width=3 * S)
        # janela + raio de luz
        wx = int(W * S * rng.uniform(0.55, 0.85)); wy = int(horizon * 0.15)
        d.rectangle([wx, wy, wx + 70 * S, wy + 260 * S], fill=(250, 252, 255), outline=PALETTE["outline"], width=5 * S)
        ray = Image.new("L", im.size, 0); rd = ImageDraw.Draw(ray)
        rd.polygon([(wx, wy), (wx + 70 * S, wy + 260 * S), (vx - 200 * S, H * S), (vx - 520 * S, H * S)], fill=70)
        ray = ray.filter(ImageFilter.GaussianBlur(30 * S))
        im = Image.composite(Image.new("RGB", im.size, light), im, ray)
        d = ImageDraw.Draw(im)
        # personagem
        cx = int(W * S * rng.uniform(0.32, 0.62)); scale = rng.uniform(0.9, 1.25) * S
        feet = int(horizon + (H * S - horizon) * rng.uniform(0.35, 0.6))
        self._character(d, cx, feet, scale, BODY_COLORS[meta.get("character", 0) % len(BODY_COLORS)], rng)
        im = im.resize((W, H), Image.LANCZOS)
        # rótulo de depuração
        d = ImageDraw.Draw(im)
        try:
            f = ImageFont.truetype(str(C.FONTS_DIR / "Montserrat-ExtraBold.ttf"), 22)
        except OSError:
            f = ImageFont.load_default()
        label = f"PLACEHOLDER #{meta.get('shot', seed)}  ·  " + meta.get("scene", "")[:220]
        y = 300
        for line in textwrap.wrap(label, 70)[:4]:
            d.text((24, y), line, font=f, fill=(255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0)); y += 28
        return im

    @staticmethod
    def _character(d, cx, feet, s, body, rng):
        ol = PALETTE["outline"]; lw = int(5 * s)
        leg = int(150 * s); bw, bh = int(120 * s), int(150 * s); hr = int(78 * s)
        bt = feet - leg - bh
        d.ellipse([cx - 90 * s, feet - 14 * s, cx + 90 * s, feet + 14 * s], fill=(0, 0, 0, 60))
        for dx in (-25, 25):   # pernas de palito
            d.line([(cx + dx * s, bt + bh - 10 * s), (cx + dx * s * 1.2, feet)], fill=ol, width=lw)
        arm = rng.choice([-1, 1])
        d.line([(cx - bw // 2 + 6, bt + 50 * s), (cx - bw, bt + (20 if arm > 0 else 120) * s)], fill=ol, width=lw)
        d.line([(cx + bw // 2 - 6, bt + 50 * s), (cx + bw, bt + (120 if arm > 0 else 10) * s)], fill=ol, width=lw)
        d.rounded_rectangle([cx - bw // 2, bt, cx + bw // 2, bt + bh], radius=int(55 * s), fill=body, outline=ol, width=lw)
        hy = bt - hr + int(12 * s)
        d.ellipse([cx - hr, hy - hr, cx + hr, hy + hr], fill=(250, 250, 248), outline=ol, width=lw)
        d.chord([cx - hr, hy - hr, cx + hr, hy + hr], 190, 350, fill=(110, 70, 40), outline=ol, width=lw)  # cabelo
        for ex in (-28, 28):   # olhos
            d.ellipse([cx + ex * s - 9 * s, hy - 4 * s, cx + ex * s + 9 * s, hy + 14 * s], fill=ol)
            d.line([(cx + ex * s - 18 * s, hy - 22 * s), (cx + ex * s + 16 * s, hy - 16 * s * rng.choice([1, 0.4]))], fill=ol, width=lw)
        mood = rng.choice(["smile", "o", "flat"])
        if mood == "smile":
            d.arc([cx - 30 * s, hy + 10 * s, cx + 30 * s, hy + 50 * s], 10, 170, fill=ol, width=lw)
        elif mood == "o":
            d.ellipse([cx - 12 * s, hy + 26 * s, cx + 12 * s, hy + 52 * s], fill=(120, 40, 40), outline=ol, width=lw)
        else:
            d.line([(cx - 22 * s, hy + 36 * s), (cx + 22 * s, hy + 34 * s)], fill=ol, width=lw)
