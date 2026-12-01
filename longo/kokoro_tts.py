"""Síntese grátis com Kokoro-82M (Apache 2.0), roda em CPU. Executado pelo Python do venv do Kokoro
(ver setup_kokoro.sh), chamado por narrator.py via subprocess.

Entrada (JSON em argv[1]): {"voice": "am_michael", "out_wav": "...", "out_json": "...",
                            "segments": [{"text": "...", "speed": 1.0, "pause_after": 0.25}, ...]}
Saída: WAV 24 kHz e um JSON no mesmo formato do alinhamento da ElevenLabs
({"alignment": {"characters", "character_start_times_seconds", "character_end_times_seconds"}}),
mais "segments": início/fim de cada segmento. Tempos vêm do próprio modelo (durações previstas), sem Whisper.
"""
import json, os, sys
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
import numpy as np, soundfile as sf
from kokoro import KPipeline

SR = 24000


def main(cfg):
    pipe = KPipeline(lang_code="a" if cfg["voice"][0] == "a" else "b", repo_id="hexgrad/Kokoro-82M")
    audio, chars, st, en, segs, t0 = [], [], [], [], [], 0.0
    lead = np.zeros(int(SR * 0.15), dtype=np.float32); audio.append(lead); t0 += len(lead) / SR
    for si, seg in enumerate(cfg["segments"]):
        seg_start = t0
        for r in pipe(seg["text"], voice=cfg["voice"], speed=seg.get("speed", 1.0), split_pattern=None):
            a = r.audio.numpy().astype(np.float32)
            toks = list(r.tokens or [])
            # corta o silêncio que o modelo põe no começo/fim de cada trecho; a pausa entre beats é nossa
            ts = [x for x in toks if x.start_ts is not None and x.end_ts is not None and any(c.isalnum() for c in x.text)]
            if ts:
                cut0 = max(0.0, ts[0].start_ts - 0.06)
                cut1 = min(len(a) / SR, ts[-1].end_ts + 0.12)
                a = a[int(cut0 * SR):int(cut1 * SR)]
                for x in toks:
                    if x.start_ts is not None: x.start_ts = max(0.0, x.start_ts - cut0)
                    if x.end_ts is not None: x.end_ts = max(0.0, x.end_ts - cut0)
            # a duração prevista da última palavra costuma incluir silêncio: corta pela energia real
            win = int(SR * 0.02)
            if len(a) > win * 4:
                env = np.convolve(np.abs(a), np.ones(win) / win, mode="same")
                loud = np.nonzero(env > 0.008)[0]
                if len(loud):
                    a = a[:min(len(a), loud[-1] + int(SR * 0.08))]
            dur = len(a) / SR
            for x in toks:
                if x.end_ts is not None: x.end_ts = min(x.end_ts, dur)
                if x.start_ts is not None: x.start_ts = min(x.start_ts, dur)
            # tokens sem tempo: interpola entre vizinhos
            prev_end = 0.0
            for k, tk in enumerate(toks):
                s = tk.start_ts if tk.start_ts is not None else prev_end
                e = tk.end_ts if tk.end_ts is not None else s
                prev_end = e
                text = tk.text + (tk.whitespace or "")
                n = max(len(tk.text), 1)
                for ci, ch in enumerate(text):
                    if ci < len(tk.text):
                        cs = s + (e - s) * ci / n; ce = s + (e - s) * (ci + 1) / n
                    else:
                        cs = ce = e
                    chars.append(ch); st.append(round(t0 + cs, 3)); en.append(round(t0 + ce, 3))
            audio.append(a); t0 += len(a) / SR
        if chars and not chars[-1].isspace():
            chars.append(" "); st.append(round(t0, 3)); en.append(round(t0, 3))
        segs.append({"index": si, "start": round(seg_start, 3), "end": round(t0, 3)})
        pause = np.zeros(int(SR * seg.get("pause_after", 0.0)), dtype=np.float32)
        audio.append(pause); t0 += len(pause) / SR
    while chars and chars[-1].isspace():
        chars.pop(); st.pop(); en.pop()
    sf.write(cfg["out_wav"], np.concatenate(audio), SR)
    al = {"characters": chars, "character_start_times_seconds": st, "character_end_times_seconds": en}
    json.dump({"alignment": al, "normalized_alignment": al, "segments": segs, "engine": "kokoro",
               "voice": cfg["voice"]}, open(cfg["out_json"], "w"))


if __name__ == "__main__":
    main(json.load(open(sys.argv[1])))
