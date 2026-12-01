"""Narrador (agente #4): transforma cada roteiro do Roteirista em narração ElevenLabs
com timestamps por palavra, para o Criador de Vídeo montar o vídeo em cima do áudio.

Uso:
    python narrator.py run                         # roteiros de hoje
    python narrator.py run --date 2026-11-27
    python narrator.py run --scripts caminho.json --slots 1 3
    python narrator.py run --mock                  # sem chave, sem gastar créditos (áudio falso)
    python narrator.py voices                      # lista vozes da conta (grátis)
    python narrator.py sample --voices Brian George --speed 1.03   # amostra curta de cada voz (gasta poucos créditos)

Precisa de ELEVENLABS_API_KEY (exceto --mock).
"""
from __future__ import annotations
import argparse, json, re, subprocess, sys
from datetime import date, datetime, timezone
from pathlib import Path

import config as C
from alignment import chars_to_words, assign_beats, caption_chunks
from schema import DailyNarration, Narration


# ---------------- áudio ----------------

def probe_duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return round(float(out), 3)


def mock_tts(text: str, speed: float, output_format: str, out_mp3: Path) -> tuple[bytes, dict]:
    """Simula a resposta da ElevenLabs: tempos plausíveis por caractere + MP3 de silêncio com a mesma duração."""
    cps = 2.75 * 5.6 * speed    # ~2.75 palavras/s * ~5.6 caracteres por palavra (com espaço)
    t, chars, st, en = 0.12, [], [], []
    for ch in text:
        d = 1 / cps
        if ch in ".!?": d += 0.30
        elif ch in ",;:—": d += 0.14
        chars.append(ch); st.append(round(t, 3)); en.append(round(t + d, 3)); t += d
    dur = t + 0.25
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                    "-t", f"{dur:.3f}", "-b:a", "192k", str(out_mp3)], check=True)
    al = {"characters": chars, "character_start_times_seconds": st, "character_end_times_seconds": en}
    return out_mp3.read_bytes(), {"alignment": al, "normalized_alignment": al}


def beat_speed(base: float, emotion: str) -> float:
    e = (emotion or "").lower()
    adj = sum(delta for words, delta in C.EMOTION_SPEED if any(w in e for w in words))
    return round(min(C.SPEED_MAX + 0.05, max(C.SPEED_MIN - 0.05, base + adj)), 3)


def kokoro_synth(script: dict, speed: float, out_mp3: Path) -> dict:
    """Kokoro: um segmento por beat, cada um com a velocidade da sua emoção e uma pausa natural depois."""
    segs = [{"text": b["voiceover"].strip(), "speed": beat_speed(speed, b.get("emotion", "")),
             "pause_after": C.BEAT_PAUSE.get(b["section"], 0.2) if i < len(script["beats"]) - 1 else 0.0}
            for i, b in enumerate(script["beats"])]
    if not Path(C.KOKORO_PYTHON).exists():   # sessão nova na nuvem: instala na primeira vez (~1-3 min)
        print("  instalando Kokoro (primeira vez nesta máquina)...")
        subprocess.run(["bash", str(C.BASE_DIR / "setup_kokoro.sh")], check=True)
    wav, js, cfg = out_mp3.with_suffix(".wav"), out_mp3.with_suffix(".kokoro.json"), out_mp3.with_suffix(".kokoro_in.json")
    cfg.write_text(json.dumps({"voice": C.KOKORO_VOICE, "out_wav": str(wav), "out_json": str(js), "segments": segs}))
    try:
        r = subprocess.run([C.KOKORO_PYTHON, str(C.BASE_DIR / "kokoro_tts.py"), str(cfg)], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("Kokoro falhou: " + r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "sem detalhes")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-ar", "44100", "-b:a", "192k", str(out_mp3)], check=True)
        data = json.loads(js.read_text())
        data["beat_speeds"] = [s["speed"] for s in segs]
        return data
    finally:
        for f in (wav, js, cfg):
            f.unlink(missing_ok=True)


def synth(text: str, speed: float, out_mp3: Path, mock: bool, settings: dict | None = None) -> tuple[dict, str]:
    if mock:
        _, data = mock_tts(text, speed, C.OUTPUT_FORMAT, out_mp3)
        return data, C.OUTPUT_FORMAT
    from eleven import tts_with_timestamps, ElevenError
    fmt = C.OUTPUT_FORMAT
    try:
        audio, data = tts_with_timestamps(text, speed, fmt, settings)
    except ElevenError as e:
        if "output_format" in str(e) or "HTTP 403" in str(e) or "subscription" in str(e).lower():
            fmt = C.FALLBACK_OUTPUT_FORMAT
            audio, data = tts_with_timestamps(text, speed, fmt, settings)
        else:
            raise
    out_mp3.write_bytes(audio)
    return data, fmt


# ---------------- texto ----------------

def delivery_of(script: dict) -> dict:
    d = {**C.DEFAULT_DELIVERY, **(script.get("delivery") or {})}
    if d["tone"] not in C.TONE_PRESETS:
        d["tone"] = C.DEFAULT_DELIVERY["tone"]
    return d


def voice_settings_for(script: dict) -> dict:
    """Preset base + tom do roteiro + ritmo. A regra 60-90 s ainda pode corrigir o speed depois."""
    d = delivery_of(script)
    s = {**C.VOICE_SETTINGS, **C.TONE_PRESETS[d["tone"]]}
    s["speed"] = round(min(C.SPEED_MAX, max(C.SPEED_MIN, s["speed"] + C.PACE_SPEED_DELTA.get(d["pace"], 0))), 3)
    return s


def _tag(text: str) -> str:
    t = re.sub(r"[\[\]]", "", (text or "")).strip()
    return f"[{t}] " if t else ""


def tts_text(script: dict) -> str:
    """Texto enviado à voz: os beats em ordem, um espaço entre eles (igual ao full_voiceover do Roteirista).
    No motor v3, cada beat começa com a emoção do Roteirista como tag ("[tense, slower] ...")."""
    if C.ENGINE != "v3":
        return " ".join(b["voiceover"].strip() for b in script["beats"])
    tone = delivery_of(script)["tone"].replace("_", " ")
    parts = []
    for i, b in enumerate(script["beats"]):
        emo = b.get("emotion") or (tone if i == 0 else "")
        parts.append(_tag(emo) + b["voiceover"].strip())
    return " ".join(parts)


def corrected_speed(speed: float, duration: float) -> float:
    if duration < C.MIN_SEC:
        target = C.TARGET_MIN_SEC
    elif duration > C.MAX_SEC:
        target = C.TARGET_MAX_SEC
    else:
        return speed
    return round(min(C.SPEED_MAX, max(C.SPEED_MIN, speed * duration / target)), 3)


# ---------------- um roteiro ----------------

def narrate(script: dict, day_dir: Path, mock: bool) -> dict:
    slot = script["slot"]
    text = tts_text(script)
    mp3 = day_dir / f"slot-{slot}.mp3"
    al_path = day_dir / f"slot-{slot}.alignment.json"
    settings = voice_settings_for(script)
    speed = settings["speed"]
    item = {"slot": slot, "title": script["title"], "script_status": script.get("status", "ready"),
            "status": "failed", "review_notes": [], "audio": None, "alignment": None,
            "voice_id": C.VOICE_ID, "model_id": C.MODEL_ID, "attempts": 0, "characters_billed": 0,
            "delivery": delivery_of(script), "voice_settings": settings}
    if script.get("status") == "needs_review":
        item["review_notes"].append("Roteirista marcou needs_review: " + "; ".join(script.get("review_notes", [])))

    engine = "mock" if mock else C.ENGINE
    if engine == "kokoro":
        text = " ".join(b["voiceover"].strip() for b in script["beats"])
    data = fmt = dur = None
    retries = C.KOKORO_MAX_RETRIES if engine == "kokoro" else C.MAX_RETRIES
    for attempt in range(retries + 1):
        item["attempts"] += 1
        try:
            if engine == "kokoro":
                data, fmt = kokoro_synth(script, speed, mp3), "mp3_44100_192"
            else:
                data, fmt = synth(text, speed, mp3, mock, settings)
                item["characters_billed"] += 0 if mock else len(text)
        except Exception as e:  # noqa: BLE001
            if engine in ("v2", "v3") and C.FALLBACK_TO_KOKORO:
                item["review_notes"].append(f"ElevenLabs falhou ({str(e)[:120]}); narrando com Kokoro (grátis).")
                engine = "kokoro"; text = " ".join(b["voiceover"].strip() for b in script["beats"])
                speed = voice_settings_for(script)["speed"]
                retries = C.KOKORO_MAX_RETRIES
                continue
            item["review_notes"].append(f"Falha na narração ({engine}): {e}")
            return item
        dur = probe_duration(mp3)
        new = corrected_speed(speed, dur)
        if new == speed or attempt == retries or engine == "v3":   # v3 ignora speed
            break
        item["review_notes"].append(f"Tentativa {attempt + 1}: {dur} s com speed {speed}; regerando com speed {new}.")
        speed = new

    settings["speed"] = speed
    if engine == "kokoro":
        item["voice_id"], item["model_id"] = C.KOKORO_VOICE, C.MODEL_IDS["kokoro"]
        settings = {"speed": speed, "beat_speeds": data.get("beat_speeds")}
        item["voice_settings"] = settings
    al_path.write_text(json.dumps({"slot": slot, "text": text, "voice_id": item["voice_id"], "model_id": item["model_id"],
                                   "output_format": fmt, "voice_settings": settings, "delivery": item["delivery"], **data},
                                  ensure_ascii=False))
    words = chars_to_words(data["alignment"])
    words, beats = assign_beats(words, script["beats"])
    notes_from_beats = [] if len(words) == sum(len([t for t in b["voiceover"].split() if any(c.isalnum() for c in t)]) for b in script["beats"]) else ["Beats aproximados."]
    chunks = caption_chunks(words, script["beats"])
    speech_start, speech_end = words[0]["start"], words[-1]["end"]

    status = "ready"
    if dur < C.MIN_SEC:
        status = "too_short"; item["review_notes"].append(f"Áudio com {dur} s, abaixo de {C.MIN_SEC:.0f} s mesmo com speed {speed}. O roteiro precisa de mais texto.")
    elif dur > C.MAX_SEC:
        status = "too_long"; item["review_notes"].append(f"Áudio com {dur} s, acima de {C.MAX_SEC:.0f} s mesmo com speed {speed}.")
    elif item["script_status"] == "needs_review":
        status = "needs_review"
    item.update({"status": status, "audio": mp3.name, "alignment": al_path.name, "output_format": fmt,
                 "duration_sec": dur, "speech_start": speech_start, "speech_end": speech_end,
                 "words_per_sec": round(len(words) / max(speech_end - speech_start, 0.1), 3),
                 "speed_used": speed, "words": words, "beats": beats, "caption_chunks": chunks})
    item["review_notes"] += notes_from_beats
    return item


# ---------------- calibração para o Roteirista ----------------

def update_calibration(items: list[dict], day: str, mock: bool):
    if mock:
        return
    real = [i for i in items if i.get("words_per_sec")]
    if not real:
        return
    cal = json.loads(C.CALIBRATION_FILE.read_text()) if C.CALIBRATION_FILE.exists() else {"samples": []}
    for i in real:
        cal["samples"].append({"date": day, "slot": i["slot"], "words": len(i["words"]), "duration_sec": i["duration_sec"],
                               "words_per_sec_total": round(len(i["words"]) / i["duration_sec"], 3), "speed": i["speed_used"],
                               "voice": i.get("voice_id")})
    cal["samples"] = cal["samples"][-200:]
    cur = real[-1].get("voice_id")   # média só da voz atual (vozes diferentes falam em ritmos diferentes)
    vals = [s["words_per_sec_total"] for s in cal["samples"] if s.get("voice") == cur][-50:] or \
           [s["words_per_sec_total"] for s in cal["samples"]]
    cal["voice"] = cur
    cal["words_per_sec_avg"] = round(sum(vals) / len(vals), 3)
    cal["note"] = "Palavras por segundo medidas sobre a duração total do arquivo. O Roteirista pode usar no lugar do palpite WORDS_PER_SEC."
    C.CALIBRATION_FILE.write_text(json.dumps(cal, indent=1))


# ---------------- comandos ----------------

def run(scripts_path: Path, slots: list[int] | None, mock: bool) -> Path:
    src = json.loads(scripts_path.read_text())
    day = src["date"]
    # roteiros fora da pasta oficial do Roteirista (fixtures, testes) nunca vão para a pasta do dia
    official = scripts_path.resolve().parent == C.SCRIPTS_DIR.resolve()
    day_dir = C.AUDIO_DIR / day if official and not mock else C.AUDIO_DIR / "test" / scripts_path.stem
    day_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = day_dir / "manifest.json"
    previous = {}
    if manifest_path.exists():
        previous = {i["slot"]: i for i in json.loads(manifest_path.read_text()).get("items", [])}
    items = dict(previous)
    for s in src["scripts"]:
        if slots and s["slot"] not in slots:
            continue
        print(f"slot {s['slot']}: {s['title']}")
        it = narrate(s, day_dir, mock)
        print(f"  {it['status']}: {it.get('duration_sec')} s, {len(it.get('words', []))} palavras, speed {it.get('speed_used')}")
        items[s["slot"]] = it
    out = DailyNarration(date=day, generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         scripts_file=str(scripts_path.resolve()), mock=mock,
                         voice={"engine": C.ENGINE, "voice_id": C.KOKORO_VOICE if C.ENGINE == "kokoro" else C.VOICE_ID,
                                "name": C.KOKORO_VOICE if C.ENGINE == "kokoro" else C.VOICE_NAME, "model_id": C.MODEL_ID,
                                "settings": C.VOICE_SETTINGS, "output_format": C.OUTPUT_FORMAT},
                         items=[items[k] for k in sorted(items)])
    manifest_path.write_text(out.model_dump_json(indent=1))
    if official:   # testes não entram na calibração do Roteirista
        update_calibration([items[k] for k in items if not slots or k in slots], day, mock)
    print(f"manifest: {manifest_path}")
    return manifest_path


SAMPLE_TEXT = ("In 1971, a man spent eleven months digging a tunnel from a rented shop into the vault next door. "
               "He walked out with more than a million dollars. But the mistake that caught him had nothing to do with the tunnel.")


def sample(voices: list[str], speed: float):
    out_dir = C.DATA_DIR / "samples"; out_dir.mkdir(parents=True, exist_ok=True)
    import eleven
    for name in voices:
        C.VOICE_ID = C.CANDIDATE_VOICES.get(name, name)
        audio, _ = eleven.tts_with_timestamps(SAMPLE_TEXT, speed, C.FALLBACK_OUTPUT_FORMAT)
        p = out_dir / f"{name}-speed{speed}.mp3"; p.write_bytes(audio)
        print(f"{name}: {p} ({probe_duration(p)} s)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("--date", default=date.today().isoformat())
    r.add_argument("--scripts", type=Path); r.add_argument("--slots", type=int, nargs="*"); r.add_argument("--mock", action="store_true")
    sub.add_parser("voices")
    s = sub.add_parser("sample"); s.add_argument("--voices", nargs="+", default=list(C.CANDIDATE_VOICES))
    s.add_argument("--speed", type=float, default=C.VOICE_SETTINGS["speed"])
    a = ap.parse_args()
    if a.cmd == "run":
        path = a.scripts or (C.SCRIPTS_DIR / f"{a.date}.json")
        if not path.exists():
            sys.exit(f"Sem roteiros em {path}. Rode o Roteirista primeiro.")
        run(path, a.slots, a.mock)
    elif a.cmd == "voices":
        import eleven
        for v in eleven.list_voices():
            labels = v.get("labels", {})
            print(f"{v['voice_id']}  {v['name']:<22} {labels.get('gender','')} {labels.get('accent','')} {labels.get('use_case', labels.get('description',''))}")
    elif a.cmd == "sample":
        sample(a.voices, a.speed)


if __name__ == "__main__":
    main()
