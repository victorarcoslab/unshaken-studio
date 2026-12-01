"""Gerador de imagens pago (OpenAI Images). NÃO TESTADO: falta chave e aprovação de custo.

Ativado só com IMAGE_PROVIDER=openai e ALLOW_PAID=1. Precisa de OPENAI_API_KEY.
PALPITE de custo: ~US$ 0,17-0,25 por imagem 1024x1536 em qualidade alta; ~25-35 tomadas por vídeo
(menos com reuse_image_of) => ~US$ 5-8 por vídeo, ~US$ 25-40 por dia com 5 vídeos. Conferir na tabela atual.
"""
from __future__ import annotations
import base64
import io
import os
import httpx
from PIL import Image
import config as C
from style import NEGATIVE

MODEL = os.environ.get("OPENAI_IMAGE_MODEL", "gpt-image-1")   # PALPITE: trocar pelo modelo atual da OpenAI


class OpenAIImages:
    name = "openai"

    def __init__(self):
        self.key = os.environ["OPENAI_API_KEY"]

    def generate(self, prompt: str, seed: int = 0, meta: dict | None = None) -> Image.Image:
        w, h = C.IMAGE_SIZE
        r = httpx.post(
            "https://api.openai.com/v1/images/generations",
            headers={"Authorization": f"Bearer {self.key}"},
            json={"model": MODEL, "prompt": f"{prompt}\nAvoid: {NEGATIVE}", "size": f"{w}x{h}", "quality": "high", "n": 1},
            timeout=300,
        )
        r.raise_for_status()
        b64 = r.json()["data"][0]["b64_json"]
        return Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")
