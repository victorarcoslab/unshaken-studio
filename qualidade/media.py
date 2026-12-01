"""Medições do MP4 com ffmpeg/ffprobe + numpy (tudo grátis e local)."""
from __future__ import annotations
import json
import re
import subprocess
from pathlib import Path

import numpy as np

SR = 16000          # taxa usada para comparar áudios
HOP = 0.02          # 20 ms por quadro de análise


def run(cmd: list[str], timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def probe(path: Path) -> dict:
    r = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)])
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:300] or "ffprobe falhou")
    return json.loads(r.stdout)


def decode_audio(path: Path, sr: int = SR) -> np.ndarray:
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(sr),
                        "-f", "f32le", "-"], capture_output=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode(errors="ignore")[:300])
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def band_features(x: np.ndarray, sr: int = SR) -> np.ndarray:
    """Fluxo espectral por banda de voz (300-3400 Hz), um vetor a cada 20 ms. Robusto a música por baixo,
    loudnorm e compressão: o que importa é *quando* cada banda acende, que é a assinatura da fala."""
    hop = int(sr * HOP)
    win = hop * 2
    n = max(0, (len(x) - win) // hop)
    if n < 10:
        return np.zeros((0, 16), np.float32)
    idx = np.arange(win)[None, :] + hop * np.arange(n)[:, None]
    frames = x[idx] * np.hanning(win)[None, :]
    spec = np.abs(np.fft.rfft(frames, axis=1)) ** 2
    freqs = np.fft.rfftfreq(win, 1 / sr)
    edges = np.geomspace(300, 3400, 17)
    bands = np.stack([spec[:, (freqs >= a) & (freqs < b)].sum(1) for a, b in zip(edges[:-1], edges[1:])], 1)
    logb = np.log(bands + 1e-9)
    flux = np.maximum(np.diff(logb, axis=0, prepend=logb[:1]), 0)
    flux = (flux - flux.mean(0)) / (flux.std(0) + 1e-6)
    return flux.astype(np.float32)


def _corr(a: np.ndarray, b: np.ndarray) -> float:
    a = a.ravel() - a.mean()
    b = b.ravel() - b.mean()
    d = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / d) if d > 0 else 0.0


def match_narration(video_audio: np.ndarray, narration_audio: np.ndarray, max_offset: float = 3.0,
                    window: float = 5.0) -> dict:
    """Confere se a voz do vídeo é esta narração. Retorna deslocamento (s) e correlação por janela de 5 s."""
    fv, fn = band_features(video_audio), band_features(narration_audio)
    if len(fv) == 0 or len(fn) == 0:
        return {"offset": 0.0, "global": 0.0, "windows": [], "median": 0.0, "min": 0.0}
    ev, en = fv.sum(1), fn.sum(1)
    L = min(len(en), int(30 / HOP))
    best, best_lag = -1.0, 0
    for lag in range(-int(max_offset / HOP), int(max_offset / HOP) + 1):
        a0 = max(0, lag)
        b0 = max(0, -lag)
        m = min(L, len(ev) - a0, len(en) - b0)
        if m < 50:
            continue
        c = _corr(ev[a0:a0 + m], en[b0:b0 + m])
        if c > best:
            best, best_lag = c, lag
    w = int(window / HOP)
    wins = []
    for s in range(0, len(fn) - w // 2, w):
        seg = fn[s:s + w]
        a0 = s + best_lag
        if a0 < 0 or a0 + len(seg) > len(fv):
            wins.append({"t": round(s * HOP, 1), "corr": 0.0})
            continue
        # pequena folga de ±60 ms para variações de quadro
        c = max(_corr(fv[a0 + d:a0 + d + len(seg)], seg) for d in (-3, -2, -1, 0, 1, 2, 3)
                if 0 <= a0 + d and a0 + d + len(seg) <= len(fv))
        wins.append({"t": round(s * HOP, 1), "corr": round(c, 3)})
    cs = [x["corr"] for x in wins] or [0.0]
    return {"offset": round(best_lag * HOP, 3), "global": round(best, 3), "windows": wins,
            "median": round(float(np.median(cs)), 3), "min": round(float(min(cs)), 3)}


def loudness(path: Path) -> dict:
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", "ebur128=peak=true",
             "-f", "null", "-"])
    tail = r.stderr[r.stderr.rfind("Summary:"):]
    def num(pat):
        m = re.search(pat, tail)
        return float(m.group(1)) if m else None
    return {"lufs": num(r"I:\s+(-?[\d.]+) LUFS"), "lra": num(r"LRA:\s+(-?[\d.]+) LU"),
            "true_peak": num(r"Peak:\s+(-?[\d.]+) dBFS")}


def video_scan(path: Path) -> dict:
    """Uma passada decodificando tudo: quadros pretos, congelados e erros de decodificação."""
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-v", "info", "-i", str(path), "-an",
             "-vf", "scale=540:960,blackdetect=d=0.25:pix_th=0.08:pic_th=0.95,freezedetect=n=-60dB:d=0.9",
             "-f", "null", "-"])
    err = r.stderr
    black = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err)]
    fs = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", err)]
    fe = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", err)]
    freezes = list(zip(fs, fe + [None] * (len(fs) - len(fe))))
    bad = [l for l in err.splitlines() if re.search(r"(error|corrupt|invalid|missing picture|concealing)", l, re.I)
           and "blackdetect" not in l and "freezedetect" not in l]
    return {"black": black, "freezes": freezes, "decode_errors": bad[:10], "returncode": r.returncode}


def frame_at(path: Path, t: float, out: Path, width: int = 360) -> Path:
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0, t):.3f}", "-i", str(path), "-frames:v", "1",
         "-vf", f"scale={width}:-2", "-q:v", "3", str(out)])
    return out


def frame_stats(img_path: Path) -> dict:
    from PIL import Image
    im = np.asarray(Image.open(img_path).convert("L"), dtype=np.float32)
    return {"mean": float(im.mean()), "std": float(im.std())}
