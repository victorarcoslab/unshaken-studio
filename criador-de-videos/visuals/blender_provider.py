"""Provedor grátis: o Claude descreve a cena como dados (spec) e o Blender renderiza. Sem rede, sem custo."""
from __future__ import annotations
import random
import tempfile
from pathlib import Path
from PIL import Image


class BlenderProvider:
    name = "blender"

    def generate(self, prompt: str, seed: int = 0, meta: dict | None = None) -> Image.Image:
        from . import blender_scene as B
        meta = meta or {}
        chars = meta.get("characters") or []
        spec = meta.get("spec") or B.spec_from_text(meta.get("scene", prompt), chars, random.Random(seed))
        out = Path(tempfile.mkdtemp()) / "shot.png"
        B.render_shot(spec, chars, out, seed=seed, variant=meta.get("variant"))
        img = Image.open(out).convert("RGB")
        # rede de segurança da "mancha preta": se sair um bloco de preto puro, renderiza de novo com os objetos
        # bem separados em profundidade (até 2 vezes) e fica com a imagem com a menor mancha
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        import blackspot
        best, best_f = img, blackspot.largest_black_blob(img)
        for step in (0.7, 1.2):
            if best_f <= blackspot.LIMIT or not (spec.get("props") or []):
                break
            print(f"[blender] mancha preta ({best_f:.1%}) na tomada {meta.get('shot')}: renderizando de novo")
            B.render_shot(spec, chars, out, seed=seed, variant=meta.get("variant"), depth_step=step)
            again = Image.open(out).convert("RGB")
            f = blackspot.largest_black_blob(again)
            if f < best_f:
                best, best_f = again, f
        return best
