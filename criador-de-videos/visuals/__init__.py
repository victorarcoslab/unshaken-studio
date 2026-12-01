"""Provedores de imagem. Cada um devolve um PIL.Image RGB já no tamanho de trabalho (quadro x OVERSCAN)."""
from __future__ import annotations
import hashlib
import os
from pathlib import Path
from PIL import Image, ImageFilter
import config as C

WORK_W, WORK_H = int(C.WIDTH * C.OVERSCAN), int(C.HEIGHT * C.OVERSCAN)


def fit_cover(img: Image.Image, w: int = WORK_W, h: int = WORK_H) -> Image.Image:
    """Escala para cobrir w x h (LANCZOS) e corta o centro. Um leve unsharp compensa o upscale."""
    img = img.convert("RGB")
    s = max(w / img.width, h / img.height)
    nw, nh = round(img.width * s), round(img.height * s)
    big = img.resize((nw, nh), Image.LANCZOS)
    x, y = (nw - w) // 2, (nh - h) // 2
    out = big.crop((x, y, x + w, y + h))
    if s > 1.2:
        out = out.filter(ImageFilter.UnsharpMask(radius=1.6, percent=60, threshold=2))
    return out


def get_provider(name: str | None = None):
    name = name or os.environ.get("IMAGE_PROVIDER") or C.IMAGE_PROVIDER
    if name == "blender":
        from .blender_provider import BlenderProvider
        return BlenderProvider()
    if name == "placeholder":
        from .placeholder import PlaceholderProvider
        return PlaceholderProvider()
    if name == "openai":
        if os.environ.get("ALLOW_PAID") != "1":
            raise RuntimeError("Provedor pago 'openai' bloqueado: defina ALLOW_PAID=1 depois da aprovação do the owner.")
        from .openai_images import OpenAIImages
        return OpenAIImages()
    raise ValueError(f"provedor de imagem desconhecido: {name}")


def cached(provider, prompt: str, seed: int, meta: dict) -> Image.Image:
    """Mesmo prompt + provedor = mesma imagem do cache, sem pagar de novo."""
    import json as _j
    extra = _j.dumps([meta.get("spec"), meta.get("characters"), meta.get("variant")], sort_keys=True) if provider.name == "blender" else ""
    key = hashlib.sha256(f"{provider.name}|{seed}|{prompt}|{extra}".encode()).hexdigest()[:24]
    p = C.CACHE_DIR / provider.name / f"{key}.png"
    if p.exists():
        img = Image.open(p).convert("RGB")
        if provider.name != "blender":
            return img
        try:                                    # imagem antiga do cache com "mancha preta": refaz
            import blackspot
            if not blackspot.has_black_spot(img):
                return img
            print(f"[cache] {p.name} tem mancha preta: renderizando de novo")
        except Exception:  # noqa: BLE001
            return img
    img = fit_cover(provider.generate(prompt, seed=seed, meta=meta))
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.stem}.{os.getpid()}.tmp.png")     # outro criador pode ler o cache ao mesmo tempo
    img.save(tmp)
    os.replace(tmp, p)
    return img
