"""Teste rápido (~3 min) para rodar antes e depois de qualquer melhoria: se falhar, a mudança é desfeita.

  python selftest.py            -> imprime OK / FALHOU e salva uma folha de conferência em data/selftest/sheet.jpg
"""
from __future__ import annotations
import os
import sys
import traceback
from pathlib import Path

os.environ.setdefault("BLENDER_RES_PERCENT", "30")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
import captions  # noqa: E402
import planner  # noqa: E402

OUT = Path(__file__).resolve().parent / "data" / "selftest"
CHARS = [{"name": "Bill, the fund manager", "look": "slicked grey hair, navy capsule body, red tie, tiny glasses"},
         {"name": "Max, the shopper", "look": "messy brown hair, orange capsule body, green beanie"}]
SPECS = [
    {"env": "office", "time": "day", "characters": [{"name": "Bill, the fund manager", "expression": "smirk", "pose": "point", "x": -0.3}],
     "props": [{"kind": "price_tag", "label": "$27M", "x": 0.5, "size": 1.5, "lift": 0.6}], "framing": "medium"},
    {"env": "street", "time": "sunset", "characters": [{"name": "Max, the shopper", "expression": "happy", "pose": "walk", "x": 0}],
     "props": [], "framing": "wide"},
    {"env": "studio", "time": "day", "characters": [], "props": [{"kind": "chart_up", "x": 0, "size": 1.8}], "framing": "medium", "focus": "prop"},
]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    errors, imgs = [], []
    try:   # cortes e legendas com palavras sintéticas
        words = [{"i": i, "text": w, "clean": w.strip(".,"), "start": i * 0.35, "end": i * 0.35 + 0.3, "beat": i // 12}
                 for i, w in enumerate(("This guy saved three hundred dollars, and still lost money. " * 6).split())]
        shots = planner.cut_points(words, [{}] * 4, words[-1]["end"] + 0.3)
        assert all(1.0 <= s["end"] - s["start"] <= 5 for s in shots[:-1]), "tomada fora de 1-5 s"
        ch = captions.chunk_words(words)
        assert ch and all(len(c["words"]) <= 3 for c in ch), "legenda com palavras demais"
        assert "Dialogue:" in captions.to_ass(ch)
    except Exception:  # noqa: BLE001
        errors.append("cortes/legendas: " + traceback.format_exc(limit=2))
    if os.environ.get("VIDEO_ENGINE", "anim") == "anim":      # motor padrão desde 2026-11-29
        return _anim(errors)
    from visuals import blender_scene as B, cartoon
    try:
        for e in cartoon.EXPRESSIONS[:3]:
            cartoon.draw(cartoon.parse_look(CHARS[0]["look"]), e, "stand", height_px=300)
    except Exception:  # noqa: BLE001
        errors.append("personagem: " + traceback.format_exc(limit=2))
    for i, sp in enumerate(SPECS):
        try:
            p = OUT / f"shot{i}.png"
            B.render_shot(sp, CHARS, p, seed=i, variant=sorted(B.VARIANTS)[(i * 3) % len(B.VARIANTS)])
            a = np.asarray(Image.open(p).convert("RGB"), dtype=np.float32)
            assert a.std() > 8, "imagem quase lisa"
            assert 25 < a.mean() < 235, f"exposição estranha (média {a.mean():.0f})"
            imgs.append(Image.open(p).convert("RGB"))
        except Exception:  # noqa: BLE001
            errors.append(f"cena {i}: " + traceback.format_exc(limit=2))
    if imgs:
        h = 640; row = [im.resize((int(im.width * h / im.height), h)) for im in imgs]
        sheet = Image.new("RGB", (sum(r.width for r in row) + 10 * len(row), h), "white")
        x = 0
        for r in row:
            sheet.paste(r, (x, 0)); x += r.width + 10
        sheet.save(OUT / "sheet.jpg", quality=90)
    print("OK" if not errors else "FALHOU\n" + "\n".join(errors))
    return 0 if not errors else 1


ANIM = [
    {"env": "office", "actors": [{"name": CHARS[0]["name"], "pose": "point", "expr": "smirk", "x": -0.4}],
     "graphic": {"type": "equation", "items": ["$200", "-", "$50", "=", "$150"], "label": "profit"}, "camera": "punch"},
    {"env": "suburb", "time": "sunset", "actors": [{"name": CHARS[1]["name"], "pose": "run", "expr": "shocked", "x": -0.9, "to": 0.6}],
     "fx": ["speed_lines"], "camera": "track"},
    {"env": "studio", "actors": [{"name": CHARS[0]["name"], "pose": "cheer", "expr": "excited", "x": 0}],
     "graphic": {"type": "bars", "values": [10, 25, 60], "labels": ["A", "B", "C"]}, "fx": ["coins_rain"]},
]


def _anim(errors) -> int:
    """Motor 2D: desenha 3 tomadas típicas e confere que não estão lisas nem estouradas."""
    import anim
    imgs = []
    try:
        assert anim.ensure(), "skia não instala"
        import skia
        from anim import scenes as S
        from anim.render_video import build_looks
        from anim.shot import Shot
        looks = build_looks(CHARS)
        for i, a in enumerate(ANIM):
            sh = Shot({"start": 0, "end": 2.4, "index": i, "text": "", "anim": a}, CHARS, S.PALETTES["sunny"], looks, seed=i)
            surf = skia.Surface(1080, 1920); cv = surf.getCanvas(); cv.clear(skia.ColorWHITE)
            for t in (0.0, 1.2, 2.3):
                sh.draw(cv, t)
            arr = surf.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)[:, :, :3]
            assert arr.std() > 8 and 25 < arr.mean() < 240, f"tomada {i} lisa/estourada"
            imgs.append(Image.fromarray(arr.copy()).resize((360, 640)))
        sheet = Image.new("RGB", (370 * len(imgs), 640), "white")
        for k, im in enumerate(imgs):
            sheet.paste(im, (k * 370, 0))
        sheet.save(OUT / "sheet.jpg", quality=90)
    except Exception:  # noqa: BLE001
        errors.append("motor anim: " + traceback.format_exc(limit=3))
    print("OK" if not errors else "FALHOU\n" + "\n".join(errors))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
