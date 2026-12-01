#!/usr/bin/env python3
"""Detector da "mancha preta": blocos preto-puro sólidos que o render do Blender às vezes deixa (material sem
textura / face sem luz). O QA olha um quadro por tomada e deixa passar; aqui o vídeo INTEIRO é varrido.

  python blackscan.py VIDEO.mp4          imprime os trechos com mancha (segundos) ou "ok"
  python blackscan.py --all              varre todos os vídeos de hoje em diante

Como: 4 quadros por segundo em 270x480; pixel "preto" = R,G,B <= 10; erosão 9x9 (traço fino, cabelo, contorno
e óculos somem, bloco sólido fica). Bloco com >= MIN_PX pixels depois da erosão = mancha.
Calibrado em 2026-11-28: manchas reais dão 900-13000 px; quadros limpos dão 0. Grátis (ffmpeg + numpy).
"""
from __future__ import annotations
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

W, H, FPS = 270, 480, 4
BLACK = 10
K = 4
MIN_PX = 200
VIDEOS = Path(__file__).resolve().parent.parent / "criador-de-videos" / "data" / "videos"


def _erode(m: np.ndarray, k: int = K) -> np.ndarray:
    out = m.copy()
    for dy in range(-k, k + 1):
        out &= np.roll(m, dy, 0)
    m2 = out.copy()
    for dx in range(-k, k + 1):
        out &= np.roll(m2, dx, 1)
    return out


def scan(video: Path, fps: int = FPS) -> list[dict]:
    """Lista de {t, px} para cada quadro com mancha (t em segundos)."""
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps={fps},scale={W}:{H}",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, timeout=900)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode(errors="ignore")[:300])
    n = len(p.stdout) // (W * H * 3)
    frames = np.frombuffer(p.stdout[: n * W * H * 3], np.uint8).reshape(n, H, W, 3)
    hits = []
    for i, f in enumerate(frames):
        m = f.max(2) <= BLACK
        if m.sum() < MIN_PX:
            continue
        m[:K + 1, :] = m[-K - 1:, :] = False      # bordas (np.roll dá a volta)
        m[:, :K + 1] = m[:, -K - 1:] = False
        px = int(_erode(m).sum())
        if px >= MIN_PX:
            hits.append({"t": round(i / fps, 2), "px": px})
    return hits


def scan_cached(video: Path) -> list[dict]:
    """scan() guardado por sha256 do MP4 (data/blackscan.json): cada arquivo é varrido uma vez só."""
    import hashlib
    h = hashlib.sha256(video.read_bytes()).hexdigest()
    cache_f = Path(__file__).resolve().parent / "data" / "blackscan.json"
    try:
        cache = json.loads(cache_f.read_text())
    except Exception:  # noqa: BLE001
        cache = {}
    if h not in cache:
        cache[h] = scan(video)
        cache_f.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache_f.with_suffix(f".{__import__('os').getpid()}.tmp")
        tmp.write_text(json.dumps(cache))
        tmp.replace(cache_f)
    return cache[h]


def spans(hits: list[dict], gap: float = 0.6) -> list[tuple[float, float]]:
    out = []
    for h in hits:
        if out and h["t"] - out[-1][1] <= gap:
            out[-1][1] = h["t"]
        else:
            out.append([h["t"], h["t"]])
    return [(a, b) for a, b in out]


def describe(hits: list[dict]) -> str:
    return ", ".join(f"{a:.1f}s" if a == b else f"{a:.1f}-{b:.1f}s" for a, b in spans(hits))


def main() -> None:
    if sys.argv[1:] == ["--all"]:
        t = datetime.now(timezone.utc).date()
        for i in range(0, 11):
            d = (t + timedelta(days=i)).isoformat()
            for v in sorted((VIDEOS / d).glob("slot-*.mp4")):
                h = scan(v)
                print(f"{d} {v.stem}: " + ("MANCHA em " + describe(h) if h else "ok"))
        return
    for a in sys.argv[1:]:
        h = scan(Path(a))
        print(f"{a}: " + ("MANCHA em " + describe(h) if h else "ok"))


if __name__ == "__main__":
    main()
