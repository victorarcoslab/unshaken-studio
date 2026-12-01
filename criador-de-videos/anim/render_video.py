"""Renderiza o vídeo inteiro com o motor 2D: cada quadro é desenhado (skia) em paralelo nos núcleos da máquina
e enviado ao ffmpeg, que queima as legendas (libass) e junta o áudio mixado.
~3-6 min por vídeo de 80 s em 4 núcleos (o Blender levava ~25 min).
"""
from __future__ import annotations
import hashlib
import multiprocessing as mp
import os
import subprocess
from pathlib import Path
import numpy as np
import skia

import config as C
import render as R                      # transições (whip/flash/dissolve) reaproveitadas
from . import scenes as S
from . import character as CH
from .shot import Shot

W, H = C.WIDTH, C.HEIGHT
_STATE = {}


def build_looks(characters: list) -> dict:
    looks = {}
    for i, c in enumerate(characters or []):
        looks[c.get("name")] = CH.parse_look(c.get("look", ""), i)
    looks["_default"] = next(iter(looks.values()), CH.parse_look("", 0))
    return looks


def _init(shots, characters, variant, key):
    pal = S.PALETTES.get(variant) or S.PALETTES["sunny"]
    looks = build_looks(characters)
    base = int(hashlib.sha1(key.encode()).hexdigest(), 16) % 1000
    _STATE["shots"] = shots
    _STATE["objs"] = [Shot(s, characters, pal, looks, seed=base + s["index"]) for s in shots]
    _STATE["surf"] = skia.Surface(W, H)


def _draw(i, t):
    sh, s = _STATE["objs"][i], _STATE["shots"][i]
    cv = _STATE["surf"].getCanvas()
    cv.clear(skia.ColorWHITE)
    sh.draw(cv, max(t - s["start"], 0.0))
    return _STATE["surf"].makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)[:, :, :3]


def shot_at(t):
    shots = _STATE["shots"]
    lo = 0
    for k, s in enumerate(shots):
        if t >= s["start"]:
            lo = k
    return lo


def frame(f: int) -> bytes:
    t = f / C.FPS
    shots = _STATE["shots"]
    si = shot_at(t)
    s = shots[si]
    fr = _draw(si, t)
    n = C.TRANSITION_FRAMES.get(s.get("transition_in", "cut"), 0)
    k = f - int(round(s["start"] * C.FPS))
    if si > 0 and n and k < n:
        pf = _draw(si - 1, t)
        fr = R.transition(s["transition_in"], pf, fr, (k + 1) / (n + 1))
    return np.ascontiguousarray(fr).tobytes()


def _worker_init(shots, characters, variant, key):
    _init(shots, characters, variant, key)


def still(shots, characters, variant, key, t: float):
    """Um quadro (para capa / contact sheet)."""
    _init(shots, characters, variant, key)
    return np.array(_draw(shot_at(t), t))


def render(shots, characters, duration, ass_path: Path, audio_path: Path, out_path: Path, variant: str, key: str,
           log=print, workers: int | None = None) -> None:
    nframes = int(round(duration * C.FPS))
    x = C.X264
    vf = (f"ass={ass_path.as_posix()}:fontsdir={C.FONTS_DIR.as_posix()},"
          "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(C.FPS),
           "-i", "-", "-i", str(audio_path), "-vf", vf,
           "-c:v", "libx264", "-preset", os.environ.get("ANIM_X264_PRESET", "medium"), "-crf", "16",
           "-profile:v", x["profile"], "-level", x["level"], "-tune", "animation",
           "-pix_fmt", x["pix_fmt"], "-g", str(C.FPS * 2), "-bf", "3",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
           "-c:a", "aac", "-b:a", C.AUDIO_BITRATE, "-ar", str(C.AUDIO_RATE),
           "-movflags", "+faststart", "-t", f"{duration:.3f}", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    workers = workers or int(os.environ.get("ANIM_WORKERS", 0)) or max(1, (os.cpu_count() or 2) - 1)
    ctx = mp.get_context("fork")
    try:
        with ctx.Pool(workers, initializer=_worker_init, initargs=(shots, characters, variant, key)) as pool:
            for f, buf in enumerate(pool.imap(frame, range(nframes), chunksize=6)):
                proc.stdin.write(buf)
                if f % (C.FPS * 10) == 0:
                    log(f"[anim] {f / C.FPS:5.1f}s / {duration:.1f}s")
    finally:
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg falhou (código {rc})")
