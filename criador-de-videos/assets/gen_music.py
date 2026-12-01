"""Gera trilhas instrumentais próprias (sem direitos de terceiros) para ficar por baixo da narração.

Estilo: "explainer" leve e animado, como a trilha baixinha da referência: pad quente, arpejo em pluck,
baixo simples, kick e chimbal suaves. Cada seed muda tom, andamento, progressão e timbre.

  python assets/gen_music.py            -> assets/music/bed-01.wav ... bed-16.wav (100 s cada, 48 kHz)
"""
from __future__ import annotations
import random
import wave
from pathlib import Path
import numpy as np

SR = 48000
OUT = Path(__file__).resolve().parent / "music"
PROGS = [[0, 5, 3, 4], [0, 3, 5, 4], [5, 3, 0, 4], [0, 4, 5, 3], [3, 4, 0, 0], [0, 5, 0, 4]]
MAJOR = [0, 2, 4, 5, 7, 9, 11]


def lp(x, cut):
    a = np.exp(-2 * np.pi * cut / SR); y = np.empty_like(x); s = 0.0
    for i in range(len(x)):          # filtro de 1 polo (simples, roda uma vez por faixa)
        s = (1 - a) * x[i] + a * s; y[i] = s
    return y


def env(n, a, r):
    e = np.ones(n); na, nr = int(a * SR), int(r * SR)
    e[:na] = np.linspace(0, 1, na) if na else 1
    e[-nr:] *= np.exp(-np.linspace(0, 5, nr)) if nr else 1
    return e


def tone(f, dur, kind="tri", a=0.01, r=0.3):
    n = int(dur * SR); t = np.arange(n) / SR
    ph = (f * t) % 1
    w = {"tri": 4 * np.abs(ph - 0.5) - 1, "saw": 2 * ph - 1, "sine": np.sin(2 * np.pi * f * t)}[kind]
    return w * env(n, a, min(r, dur))


def chord_notes(root_deg, key):
    return [key + MAJOR[(root_deg + k) % 7] + 12 * ((root_deg + k) // 7) for k in (0, 2, 4)]


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def track(seed: int, seconds: float = 100) -> np.ndarray:
    rng = random.Random(seed)
    bpm = rng.choice([92, 96, 100, 104, 108]); beat = 60 / bpm; bar = 4 * beat
    key = 57 + rng.choice([0, 2, 3, 5, 7, -2])
    prog = rng.choice(PROGS); arp_kind = rng.choice(["tri", "sine"])
    n = int(seconds * SR); L = np.zeros(n); R = np.zeros(n)

    def add(sig, t0, pan=0.0, g=1.0):
        i = int(t0 * SR); j = min(n, i + len(sig))
        if i >= n:
            return
        L[i:j] += sig[: j - i] * g * (1 - pan) * 0.5 * 2 ** 0.5
        R[i:j] += sig[: j - i] * g * (1 + pan) * 0.5 * 2 ** 0.5

    nbars = int(seconds / bar) + 1
    for b in range(nbars):
        t0 = b * bar; deg = prog[b % 4]; notes = chord_notes(deg, key)
        for k, m in enumerate(notes):                     # pad
            pad = tone(hz(m), bar + 0.4, "saw", a=0.35, r=0.6) + tone(hz(m) * 1.004, bar + 0.4, "saw", a=0.35, r=0.6)
            add(pad, t0, pan=(k - 1) * 0.5, g=0.035)
        add(tone(hz(notes[0] - 24), bar, "sine", a=0.01, r=0.5), t0, g=0.22)     # baixo
        if b >= 1:                                        # arpejo entra no 2o compasso
            pattern = [0, 1, 2, 1, 0, 2, 1, 2]
            for s, p in enumerate(pattern):
                add(tone(hz(notes[p] + 12), beat / 2, arp_kind, a=0.003, r=beat / 2), t0 + s * beat / 2,
                    pan=0.3 if s % 2 else -0.3, g=0.07)
        if b >= 2:                                        # bateria leve
            for q in range(4):
                tb = t0 + q * beat
                if q in (0, 2):
                    m = int(0.25 * SR); tt = np.arange(m) / SR
                    add(np.sin(2 * np.pi * (50 + 90 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 14), tb, g=0.35)
                hat = np.random.default_rng(seed * 997 + b * 4 + q).standard_normal(int(0.05 * SR))
                hat = np.diff(hat, prepend=0) * np.exp(-np.linspace(0, 8, len(hat)))
                add(hat, tb + beat / 2, pan=0.2, g=0.025)
    L = lp(L, 6500); R = lp(R, 6500)
    out = np.stack([L, R], 1)
    fade = int(2 * SR); out[:fade] *= np.linspace(0, 1, fade)[:, None]; out[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return out / (np.abs(out).max() + 1e-9) * 0.7


def main(count: int = 16):
    """16 trilhas (Auditor do Canal 2026-11-28: 8 era pouco para 5 vídeos/dia). Só gera as que faltam."""
    OUT.mkdir(parents=True, exist_ok=True)
    for i in range(1, count + 1):
        if (OUT / f"bed-{i:02d}.wav").exists():
            continue
        a = track(2000 + i)   # canal estoico: seeds próprias, trilhas diferentes das do canal 1
        with wave.open(str(OUT / f"bed-{i:02d}.wav"), "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((a * 32767).astype(np.int16).tobytes())
        print(f"bed-{i:02d}.wav")


if __name__ == "__main__":
    main()
