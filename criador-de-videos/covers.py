"""Regrava as capas (slot-N.cover.jpg) com o cover_text do Rei do SEO, no estilo das legendas.

  python covers.py --date 2026-11-27

Lê ../rei-do-seo/data/seo/<dia>.json (por slot: tiktok.cover_text, até 6 palavras). Sem texto, a capa fica limpa.
A capa base é slot-N.cover.base.jpg (a primeira cena, guardada na primeira vez que este script roda).
"""
from __future__ import annotations
import argparse
import json
import sys
import textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402

SEO_DIR = C.AGENTS_DIR / "rei-do-seo" / "data" / "seo"


def cover_texts(date: str) -> dict[int, str]:
    f = SEO_DIR / f"{date}.json"
    if not f.exists():
        return {}
    data = json.loads(f.read_text())
    items = data.get("items") or data.get("slots") or (data if isinstance(data, list) else [])
    out = {}
    for it in items:
        t = ((it.get("tiktok") or {}).get("cover_text") or "").strip()
        if t and it.get("slot") is not None:
            out[int(it["slot"])] = t
    return out


def brand(im: Image.Image) -> Image.Image:
    """Selo discreto com o nome do canal, no alto da capa."""
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(str(C.FONTS_DIR / "Montserrat-ExtraBold.ttf"), 40)
    t = C.CHANNEL_NAME.upper()
    w = d.textlength(t, font=f)
    x0, y0 = (C.WIDTH - w) / 2 - 28, 120
    d.rounded_rectangle([x0, y0, x0 + w + 56, y0 + 68], radius=34, fill=(255, 216, 77), outline=(0, 0, 0), width=4)
    d.text((C.WIDTH / 2, y0 + 34), t, font=f, anchor="mm", fill=(25, 25, 30))
    return im


def draw_cover(base: Image.Image, text: str) -> Image.Image:
    im = base.convert("RGB").resize((C.WIDTH, C.HEIGHT), Image.LANCZOS) if base.size != (C.WIDTH, C.HEIGHT) else base.convert("RGB")
    im = brand(im)
    if not text:
        return im
    font = ImageFont.truetype(str(C.FONTS_DIR / "Montserrat-Black.ttf"), 118)
    lines = textwrap.wrap(text.upper(), 12)[:3]
    d = ImageDraw.Draw(im)
    lh = 132
    y0 = int(C.HEIGHT * 0.30) - len(lines) * lh // 2
    shadow = Image.new("L", im.size, 0); sd = ImageDraw.Draw(shadow)
    for i, ln in enumerate(lines):
        sd.text((C.WIDTH // 2, y0 + i * lh + 8), ln, font=font, anchor="mm", fill=180, stroke_width=12)
    im.paste((0, 0, 0), (0, 0), shadow.filter(ImageFilter.GaussianBlur(10)))
    for i, ln in enumerate(lines):
        color = (255, 216, 77) if any(ch.isdigit() or ch == "$" for ch in ln) else (255, 255, 255)
        d.text((C.WIDTH // 2, y0 + i * lh), ln, font=font, anchor="mm", fill=color, stroke_width=9, stroke_fill=(0, 0, 0))
    return im


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--date", required=True); a = ap.parse_args()
    vdir = C.VIDEOS_DIR / a.date
    texts = cover_texts(a.date)
    for cover in sorted(vdir.glob("slot-*.cover.jpg")):
        if cover.name.endswith(".base.jpg"):
            continue
        slot = int(cover.name.split("-")[1].split(".")[0])
        base = cover.with_name(f"slot-{slot}.cover.base.jpg")
        if not base.exists():
            Image.open(cover).save(base, quality=95)
        draw_cover(Image.open(base), texts.get(slot, "")).save(cover, quality=95)
        print(f"slot {slot}: capa {'com texto: ' + texts[slot] if slot in texts else 'sem texto'}")


if __name__ == "__main__":
    main()
