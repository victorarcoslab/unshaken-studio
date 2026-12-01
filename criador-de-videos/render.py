"""Monta os quadros: movimento de câmera suave (subpixel) sobre cada imagem + transições, e envia
direto para o ffmpeg, que queima as legendas (libass) e codifica em H.264 de alta qualidade.
"""
from __future__ import annotations
import math
import subprocess
from pathlib import Path
import numpy as np
from PIL import Image
import config as C

W, H = C.WIDTH, C.HEIGHT


def _ease(u: float) -> float:
    """Ease-in-out suave e leve: começa e termina em movimento (a câmera nunca 'para')."""
    u = min(max(u, -0.5), 1.5)
    return 0.15 * u + 0.85 * (0.5 - 0.5 * math.cos(math.pi * min(max(u, 0), 1)))


def camera_path(move: str):
    """Devolve f(u) -> (zoom, cx, cy). zoom 1.0 = imagem inteira de trabalho; OVERSCAN = pixel 1:1."""
    zmax = C.OVERSCAN * 0.97
    paths = {
        "push_in": ((1.0, .5, .5), (zmax, .5, .47)),
        "pull_out": ((zmax, .5, .47), (1.0, .5, .5)),
        "pan_left": ((1.16, .62, .5), (1.16, .38, .5)),
        "pan_right": ((1.16, .38, .5), (1.16, .62, .5)),
        "tilt_up": ((1.16, .5, .6), (1.16, .5, .4)),
        "tilt_down": ((1.16, .5, .4), (1.16, .5, .6)),
        "push_in_left": ((1.0, .55, .5), (zmax, .43, .47)),
        "push_in_right": ((1.0, .45, .5), (zmax, .57, .47)),
    }
    (z0, x0, y0), (z1, x1, y1) = paths.get(move, paths["push_in"])

    def f(u):
        e = _ease(u)
        return z0 + (z1 - z0) * e, x0 + (x1 - x0) * e, y0 + (y1 - y0) * e
    return f


def frame_at(img: Image.Image, cam, u: float) -> np.ndarray:
    z, cx, cy = cam(u)
    iw, ih = img.size
    cw, ch = iw / z, ih / z
    x0 = min(max(cx * iw - cw / 2, 0), iw - cw)
    y0 = min(max(cy * ih - ch / 2, 0), ih - ch)
    fr = img.transform((W, H), Image.EXTENT, (x0, y0, x0 + cw, y0 + ch), Image.BICUBIC)
    return np.asarray(fr)


def _motion_blur(a: np.ndarray, dx: int, dy: int) -> np.ndarray:
    """Desfoque de movimento direcional (box blur exato via soma acumulada), sem 'fantasmas' repetidos."""
    r = max(abs(dx), abs(dy)) // 2
    if r < 2:
        return a
    ax = 1 if dx else 0
    pad = [(0, 0)] * 3; pad[ax] = (r + 1, r)
    c = np.cumsum(np.pad(a.astype(np.float32), pad, mode="edge"), axis=ax)
    n = a.shape[ax]
    hi = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=ax)
    lo = np.take(c, np.arange(0, n), axis=ax)
    return ((hi - lo) / (2 * r + 1)).astype(np.uint8)


def _shift(a: np.ndarray, dx: int, dy: int) -> np.ndarray:
    out = np.zeros_like(a)
    h, w = a.shape[:2]
    xs, xd = (max(-dx, 0), max(dx, 0)); ys, yd = (max(-dy, 0), max(dy, 0))
    out[yd:h - ys, xd:w - xs] = a[ys:h - yd, xs:w - xd]
    return out


def transition(kind: str, a: np.ndarray, b: np.ndarray, p: float) -> np.ndarray:
    """p vai de 0 (início) a 1 (fim) da transição."""
    if kind == "dissolve":
        return (a * (1 - p) + b * p).astype(np.uint8)
    if kind == "flash":
        k = (1 - p) ** 2 * 0.85
        return (b * (1 - k) + 255 * k).astype(np.uint8)
    if kind.startswith("whip"):
        e = 0.5 - 0.5 * math.cos(math.pi * p)
        speed = math.sin(math.pi * p)                     # mais rápido no meio
        if kind == "whip_up":
            off = int(e * H)
            ca = _shift(a, 0, -off); cb = _shift(b, 0, H - off)
            out = np.where(np.arange(H)[:, None, None] < H - off, ca, cb)
            return _motion_blur(out, 0, int(260 * speed))
        sign = -1 if kind == "whip_left" else 1
        off = int(e * W)
        ca = _shift(a, sign * off, 0); cb = _shift(b, sign * (off - W), 0)
        cols = np.arange(W)[None, :, None]
        mask = cols < (W - off) if sign < 0 else cols >= off
        out = np.where(mask, ca, cb)
        return _motion_blur(out, int(300 * speed), 0)
    return b


def render(shots: list[dict], images: dict[int, Image.Image], duration: float, ass_path: Path,
           audio_path: Path, out_path: Path, log=print) -> None:
    nframes = int(round(duration * C.FPS))
    x = C.X264
    vf = (f"ass={ass_path.as_posix()}:fontsdir={C.FONTS_DIR.as_posix()},"
          "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(C.FPS),
           "-i", "-", "-i", str(audio_path), "-vf", vf,
           "-c:v", "libx264", "-preset", x["preset"], "-crf", x["crf"], "-profile:v", x["profile"], "-level", x["level"],
           "-pix_fmt", x["pix_fmt"], "-g", str(C.FPS * 2), "-bf", "3",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
           "-c:a", "aac", "-b:a", C.AUDIO_BITRATE, "-ar", str(C.AUDIO_RATE),
           "-movflags", "+faststart", "-t", f"{duration:.3f}", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cams = {s["index"]: camera_path(s["camera"]) for s in shots}

    si = 0
    try:
        for f in range(nframes):
            t = f / C.FPS
            while si + 1 < len(shots) and t >= shots[si + 1]["start"]:
                si += 1
            s = shots[si]
            dur = max(s["end"] - s["start"], 1e-3)
            u = (t - s["start"]) / dur
            fr = frame_at(images[s["index"]], cams[s["index"]], u)
            n = C.TRANSITION_FRAMES.get(s["transition_in"], 0)
            k = f - int(round(s["start"] * C.FPS))
            if si > 0 and n and k < n:
                prev = shots[si - 1]
                pu = (t - prev["start"]) / max(prev["end"] - prev["start"], 1e-3)
                pf = frame_at(images[prev["index"]], cams[prev["index"]], pu)
                fr = transition(s["transition_in"], pf, fr, (k + 1) / (n + 1))
            proc.stdin.write(np.ascontiguousarray(fr).tobytes())
            if f % (C.FPS * 10) == 0:
                log(f"[render] {t:5.1f}s / {duration:.1f}s")
    finally:
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg falhou (código {rc})")

