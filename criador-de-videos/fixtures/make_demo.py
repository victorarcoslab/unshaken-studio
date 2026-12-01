"""Cria uma narração de TESTE (voz robótica do espeak-ng, grátis e offline) no mesmo formato do Narrador,
a partir do roteiro de exemplo do Roteirista. Cada palavra é sintetizada separadamente, então os tempos
por palavra são exatos. Serve só para testar sincronia, cortes e legendas; a voz real vem da ElevenLabs.

  python fixtures/make_demo.py   ->  fixtures/demo/demo/{manifest.json, slot-1.wav}
"""
from __future__ import annotations
import json
import subprocess
import tempfile
import wave
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent.parent / "roteirista" / "fixtures" / "example_script.json"
OUT = HERE / "demo" / "demo"
SR = 24000


def say(word: str) -> np.ndarray:
    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        subprocess.run(["espeak-ng", "-v", "en-us+m3", "-s", "185", "-p", "45", "-w", f.name, word], check=True)
        with wave.open(f.name) as w:
            sr = w.getframerate(); a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32)
    if sr != SR:
        a = np.interp(np.arange(0, len(a), sr / SR), np.arange(len(a)), a)
    nz = np.where(np.abs(a) > 300)[0]
    return a[nz[0]: nz[-1] + 1] if len(nz) else a[:0]


def main():
    data = json.loads(SCRIPT.read_text())
    s = data["scripts"][0] if "scripts" in data else data
    OUT.mkdir(parents=True, exist_ok=True)
    pieces, words, beats, t = [np.zeros(int(0.15 * SR), np.float32)], [], [], 0.15
    for bi, b in enumerate(s["beats"]):
        b_start = t
        for tok in b["voiceover"].split():
            a = say(tok)
            words.append({"i": len(words), "text": tok, "clean": tok.strip(".,!?;:'\"—"), "start": round(t, 3),
                          "end": round(t + len(a) / SR, 3), "beat": bi})
            gap = 0.32 if tok[-1] in ".!?" else 0.16 if tok[-1] in ",;:—" else 0.03
            pieces += [a, np.zeros(int(gap * SR), np.float32)]
            t += len(a) / SR + gap
        beats.append({"index": bi, "section": b["section"], "start": round(b_start, 3), "end": round(t, 3),
                      "voiceover": b["voiceover"], "on_screen_text": b.get("on_screen_text", ""), "visual": b.get("visual", "")})
    pcm = np.concatenate(pieces)
    with wave.open(str(OUT / "slot-1.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(np.clip(pcm, -32767, 32767).astype(np.int16).tobytes())
    s2 = dict(s); s2["slot"] = 1
    (OUT / "scripts.json").write_text(json.dumps({"scripts": [s2]}, indent=2))
    manifest = {"schema_version": "1.0", "agent": "narrator", "date": "demo", "mock": True,
                "scripts_file": "scripts.json", "voice": {"engine": "espeak-ng (teste)"},
                "items": [{"slot": 1, "title": s["title"], "status": "ready", "script_status": "ready",
                           "audio": "slot-1.wav", "alignment": None, "voice_id": "espeak", "model_id": "espeak",
                           "duration_sec": round(len(pcm) / SR, 3), "speech_start": words[0]["start"],
                           "speech_end": words[-1]["end"], "words": words, "beats": beats}]}
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"{len(words)} palavras, {len(pcm) / SR:.1f}s -> {OUT}")


if __name__ == "__main__":
    main()
