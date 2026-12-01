"""Mixagem: voz do Narrador + trilha (com ducking) + whooshes discretos nas transições,
normalizada em duas passadas para -14 LUFS / -1.5 dBTP, 48 kHz.
"""
from __future__ import annotations
import hashlib
import json
import re
import subprocess
from pathlib import Path
import config as C


def _run(cmd: list[str]) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg: {r.stderr[-800:]}")
    return r.stderr


def duration_of(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip()
    return float(out)


def pick_music(key: str) -> Path | None:
    """Rodízio de trilhas (Auditor do Canal, 2026-11-28): usa a trilha MENOS usada nos últimos 30 dias de vídeos,
    evitando as que outros vídeos do mesmo dia já usam; o hash da chave só desempata. Antes era só hash, e
    bed-01 caía em 31% dos vídeos (risco de "conteúdo repetitivo" no YouTube)."""
    tracks = sorted(p for p in C.MUSIC_DIR.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".flac", ".ogg"))
    if not tracks:
        return None
    h = int(hashlib.sha1(key.encode()).hexdigest(), 16)
    parts = key.split("|")             # "<data>|<título>|<slot>" (video_creator.make_video)
    day = parts[0] if re.fullmatch(r"\d{4}-\d{2}-\d{2}", parts[0]) else ""
    me = parts[-1].strip() if len(parts) > 1 else None
    uses: dict[str, int] = {}
    same_day: set[str] = set()
    try:
        days = sorted(p for p in C.VIDEOS_DIR.iterdir() if p.is_dir() and re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.name))
        for dd in days[-34:]:
            for it in (json.loads((dd / "manifest.json").read_text()).get("items", []) if (dd / "manifest.json").exists() else []):
                mu = (it.get("audio") or {}).get("music")
                if not mu or (dd.name == day and str(it.get("slot")) == str(me)):
                    continue            # o próprio slot sendo refeito não conta
                uses[mu] = uses.get(mu, 0) + 1
                if dd.name == day:
                    same_day.add(mu)
    except Exception:  # noqa: BLE001  (sem histórico: cai no hash)
        pass
    return min(tracks, key=lambda t: (t.name in same_day, uses.get(t.name, 0), (h + tracks.index(t)) % len(tracks)))


def whoosh(path: Path) -> Path:
    """Whoosh curto sintetizado (ruído rosa filtrado com envelope), sem direitos autorais."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        _run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anoisesrc=color=pink:duration=0.32:sample_rate=48000:amplitude=0.8",
              "-af", "highpass=f=500,lowpass=f=5000,afade=t=in:d=0.16:curve=exp,afade=t=out:st=0.16:d=0.16:curve=exp,"
                     "aformat=channel_layouts=stereo", str(path)])
    return path


def mix(voice: Path, duration: float, whoosh_times: list[float], music_key: str, out: Path) -> dict:
    inputs = ["-i", str(voice)]
    fc = [f"[0:a]aresample={C.AUDIO_RATE},aformat=channel_layouts=stereo,apad,atrim=0:{duration:.3f},"
          "highpass=f=70,asplit=2[v][vside]"]
    mixes = ["[v]"]
    idx = 1
    music = pick_music(music_key)
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        fc.append(f"[{idx}:a]aresample={C.AUDIO_RATE},aformat=channel_layouts=stereo,atrim=0:{duration:.3f},"
                  f"volume={C.MUSIC_DB}dB,afade=t=in:d=0.4,afade=t=out:st={max(duration - 1.5, 0):.3f}:d=1.5[m0];"
                  f"[m0][vside]sidechaincompress=threshold=0.03:ratio={C.DUCK_RATIO}:attack=15:release=350[m]")
        mixes.append("[m]"); idx += 1
    else:
        fc[-1] = fc[-1].replace("asplit=2[v][vside]", "anull[v]")
    if C.SFX_WHOOSH and whoosh_times:
        w = whoosh(C.CACHE_DIR / "sfx" / "whoosh.wav")
        for t in whoosh_times:
            inputs += ["-i", str(w)]
            ms = max(int((t - 0.16) * 1000), 0)
            fc.append(f"[{idx}:a]volume={C.SFX_DB}dB,adelay={ms}|{ms}[w{idx}]")
            mixes.append(f"[w{idx}]"); idx += 1
    fc.append(f"{''.join(mixes)}amix=inputs={len(mixes)}:normalize=0:duration=first,atrim=0:{duration:.3f}[pre]")
    pre = out.with_suffix(".pre.wav")
    _run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[pre]",
          "-c:a", "pcm_s24le", str(pre)])
    # loudnorm em duas passadas (linear, sem "bombear")
    ln = f"loudnorm=I={C.LOUDNESS_LUFS}:TP={C.TRUE_PEAK}:LRA=11"
    err = _run(["ffmpeg", "-v", "info", "-y", "-i", str(pre), "-af", ln + ":print_format=json", "-f", "null", "-"])
    m = json.loads(re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", err, re.S)[-1])
    ln2 = (f"{ln}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
           f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    _run(["ffmpeg", "-v", "error", "-y", "-i", str(pre), "-af", ln2 + f",aresample={C.AUDIO_RATE}", "-c:a", "pcm_s24le", str(out)])
    pre.unlink(missing_ok=True)
    return {"music": music.name if music else None, "whooshes": len(whoosh_times), "measured_lufs_in": m["input_i"]}
