"""Criador de Vídeos (agente #3): narração + roteiro -> MP4 vertical 1080x1920 pronto para postar.

Uso:
  python video_creator.py --date 2026-11-27                # todos os slots prontos do dia
  python video_creator.py --date 2026-11-27 --slot 1       # um só
  python video_creator.py --demo                           # vídeo de teste com a narração de fixtures/

Variáveis: ANTHROPIC_API_KEY (planejador de tomadas), IMAGE_PROVIDER=placeholder|openai, ALLOW_PAID=1.
"""
from __future__ import annotations
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402
import audio  # noqa: E402
import captions  # noqa: E402
import inputs  # noqa: E402
import planner  # noqa: E402
import render  # noqa: E402
import claims  # noqa: E402
from style import image_prompt  # noqa: E402
from visuals import cached, get_provider  # noqa: E402

USABLE = {"ready", "needs_review"}
VARIANT_HISTORY = C.DATA_DIR / "variant_history.json"


ENGINE = os.environ.get("VIDEO_ENGINE", "toon")     # anim = motor 2D animado (padrão desde 2026-11-29); blender = antigo


def pick_variant(key: str, engine: str = "blender") -> str:
    """Variante visual do vídeo: nunca repete nenhuma das últimas 5 usadas (o mesmo vídeo re-renderizado mantém a sua)."""
    import hashlib
    if engine == "anim":
        from anim.scenes import PALETTES as VARIANTS
        key = key + "|anim"
    else:
        from visuals.blender_scene import VARIANTS
    with claims.locked("variant_history"):      # dois criadores em paralelo: ler-escolher-gravar sem corrida
        return _pick_variant(key, hashlib, VARIANTS)


def _pick_variant(key, hashlib, VARIANTS) -> str:
    """Nunca repete as últimas 5 variantes nem uma variante já usada por outro vídeo do MESMO dia
    (o revisor reprovou dois night_neon em 30/11). Re-render mantém a sua, salvo se colidir com um slot do dia
    registrado antes dele: aí escolhe outra."""
    hist = json.loads(VARIANT_HISTORY.read_text()) if VARIANT_HISTORY.exists() else []
    day = key.split("|", 1)[0]
    same_day = lambda h: h.get("key", "").split("|", 1)[0] == day and h.get("key") != key
    for n, h in enumerate(hist):
        if h.get("key") == key:
            if not any(same_day(o) and o.get("variant") == h["variant"] for o in hist[:n]):
                return h["variant"]
            hist.pop(n)                      # colide com um slot anterior do mesmo dia: escolhe de novo
            break
    avoid = {h["variant"] for h in hist[-5:]} | {h["variant"] for h in hist if same_day(h)}
    names = sorted(VARIANTS)
    start = int(hashlib.sha1(key.encode()).hexdigest(), 16) % len(names)
    order = [names[(start + k) % len(names)] for k in range(len(names))]
    day_used = {h["variant"] for h in hist if same_day(h)}
    choice = next((v for v in order if v not in avoid), None) or next((v for v in order if v not in day_used), names[start])
    hist.append({"key": key, "variant": choice, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    VARIANT_HISTORY.parent.mkdir(parents=True, exist_ok=True)
    claims.write_atomic(VARIANT_HISTORY, json.dumps(hist[-200:], indent=1))
    return choice

def make_video(item: dict, ndir: Path, script: dict, out_dir: Path, provider_name: str | None,
               use_claude: bool | None, allow_short: bool, plan_only: bool = False, log=print) -> dict:
    t0 = time.time()
    slot = item["slot"]
    rec = {"slot": slot, "title": item.get("title") or script.get("title", ""), "status": "failed", "notes": []}
    if item.get("status") not in USABLE:
        rec["status"] = "skipped"; rec["notes"].append(f"narração com status {item.get('status')}")
        return rec
    voice = ndir / item["audio"]
    words = inputs.words_from_item(item, ndir)
    beats = item.get("beats") or script.get("beats") or [{"section": "body", "visual": ""}]
    audio_dur = item.get("duration_sec") or audio.duration_of(voice)
    speech_end = item.get("speech_end") or (words[-1]["end"] if words else audio_dur)
    duration = round(min(audio_dur, speech_end + C.TAIL_SEC) if audio_dur >= speech_end else speech_end + C.TAIL_SEC, 3)
    if duration < C.MIN_SEC and not allow_short:
        rec["status"] = "too_short"; rec["notes"].append(f"{duration:.1f}s < {C.MIN_SEC}s: não renderizado")
        return rec
    if duration > C.MAX_SEC:
        rec["notes"].append(f"{duration:.1f}s passa de {C.MAX_SEC}s")

    characters = script.get("characters") or []
    out_dir.mkdir(parents=True, exist_ok=True)
    plan_file = out_dir / f"slot-{slot}.plan.json"
    if plan_only:
        shots = planner.cut_points(words, beats, duration)
        planner.export(shots, beats, characters, rec["title"], plan_file)
        rec.update({"status": "plan_exported", "plan": plan_file.name, "shots": len(shots)})
        return rec
    shots, plan_via = planner.plan(words, beats, duration, characters, rec["title"], use_claude, plan_file)
    log(f"[slot {slot}] {len(shots)} tomadas ({plan_via}), {duration:.1f}s")
    if ENGINE == "traco" and provider_name is None:
        try:
            return make_video_traco(rec, item, ndir, script, out_dir, shots, plan_via, words, beats, characters, voice, duration, t0, log)
        except Exception as e:  # noqa: BLE001 - nunca cai para um estilo reprovado: falha e vira alerta
            log(f"[slot {slot}] motor traco falhou ({e})")
            rec["notes"].append(f"motor traco falhou: {str(e)[:300]}")
            return rec
    if ENGINE == "toon" and provider_name is None:
        try:
            return make_video_toon(rec, item, ndir, script, out_dir, shots, plan_via, words, beats, voice, duration, t0, log)
        except Exception as e:  # noqa: BLE001 - o motor antigo fica de reserva: 5 vídeos por dia nunca param
            log(f"[slot {slot}] motor toon falhou ({e}); usando o motor anim")
            rec["notes"].append(f"motor toon falhou: {str(e)[:200]}")
    if ENGINE in ("anim", "toon") and provider_name is None:
        import anim
        if anim.ensure():
            return make_video_anim(rec, item, ndir, script, out_dir, shots, plan_via, words, beats, characters,
                                   voice, duration, t0, log)
        rec["notes"].append("motor anim indisponível (skia não instalou): usando Blender")

    provider = get_provider(provider_name)
    variant = pick_variant(f"{ndir.name}|{slot}|{rec['title']}")
    log(f"[slot {slot}] variante visual: {variant}")
    char_index = 0
    images = {}
    for s in shots:
        if s.get("reuse_image_of") is not None and s["reuse_image_of"] in images:
            images[s["index"]] = images[s["reuse_image_of"]]
            s["image"] = f"reuse:{s['reuse_image_of']}"
            continue
        prompt = image_prompt(s["scene"], characters)
        s["image_prompt"] = prompt
        images[s["index"]] = cached(provider, prompt, seed=slot * 1000 + s["index"],
                                    meta={"shot": s["index"], "beat": s["beat"], "scene": s["scene"], "character": char_index,
                                          "spec": s.get("spec"), "characters": characters, "variant": variant})
        s["image"] = provider.name
    n_generated = sum(1 for s in shots if s.get("image") == provider.name)

    chunks = captions.chunk_words(words, beats)
    out_dir.mkdir(parents=True, exist_ok=True)
    ass = out_dir / f"slot-{slot}.ass"
    ass.write_text(captions.to_ass(chunks))

    whooshes = [s["start"] for s in shots if s["transition_in"].startswith("whip")]
    mix_path = out_dir / f"slot-{slot}.mix.wav"
    mix_info = audio.mix(voice, duration, whooshes, f"{out_dir.name}|{item.get('title')}|{slot}", mix_path)
    if not mix_info["music"]:
        rec["notes"].append("sem trilha: coloque músicas livres de direitos em assets/music/")

    mp4 = out_dir / f"slot-{slot}.mp4"
    render.render(shots, images, duration, ass, mix_path, mp4, log=log)
    mix_path.unlink(missing_ok=True)
    cover = out_dir / f"slot-{slot}.cover.jpg"
    images[shots[0]["index"]].convert("RGB").save(cover, quality=95)
    cover.with_name(f"slot-{slot}.cover.base.jpg").unlink(missing_ok=True)   # covers.py recria a base

    rec.update({
        "status": "ready" if item.get("status") == "ready" and provider.name != "placeholder" else "needs_review",
        "video": mp4.name, "cover": cover.name, "subtitles": ass.name,
        "duration_sec": duration, "width": C.WIDTH, "height": C.HEIGHT, "fps": C.FPS,
        "shots": len(shots), "images_generated": n_generated, "visual_variant": variant, "image_provider": provider.name, "planner": plan_via,
        "caption_chunks": len(chunks), "audio": mix_info,
        "post": {k: script.get(k) for k in ("title", "caption", "hashtags", "disclaimer")},
        "render_sec": round(time.time() - t0, 1),
        "shot_list": [{k: s.get(k) for k in ("index", "start", "end", "text", "scene", "spec", "camera", "transition_in", "image")}
                      for s in shots],
    })
    if provider.name == "placeholder":
        rec["notes"].append("imagens provisórias (placeholder): não postar")
    (out_dir / f"slot-{slot}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False))
    log(f"[slot {slot}] pronto: {mp4} ({rec['render_sec']}s)")
    return rec


def make_video_toon(rec, item, ndir, script, out_dir, shots, plan_via, words, beats, voice, duration, t0, log):
    """Estilo aprovado pelo the owner em 2026-11-30 (bonecos palito, fundos ilustrados, legenda amarela)."""
    import toon_engine as TE
    slot = item["slot"]
    for s in shots:
        s.setdefault("text", "")
    chunks = captions.chunk_words(words, beats)
    ass = out_dir / f"slot-{slot}.ass"          # as legendas são queimadas pelo toon; o .ass fica para o QA conferir o texto
    ass.write_text(captions.to_ass(chunks))
    mp4 = out_dir / f"slot-{slot}.mp4"
    tmp = out_dir / f"slot-{slot}.rendering.mp4"
    info = TE.render(shots, out_dir / f"slot-{slot}.plan.json", voice, ndir / item["alignment"], tmp,
                     f"{ndir.name}|{slot}|{rec['title']}", log=log)
    tmp.replace(mp4)
    tmp.with_suffix(".cenas.json").replace(out_dir / f"slot-{slot}.cenas.json")
    cs = next((s for s in shots if (s.get("anim") or {}).get("graphic") and s["start"] < 15), shots[0])
    cover = out_dir / f"slot-{slot}.cover.jpg"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{min(cs['start'] + 1.2, cs['end'] - 0.05):.2f}", "-i", str(mp4),
                    "-frames:v", "1", "-q:v", "2", str(cover)], check=False)
    cover.with_name(f"slot-{slot}.cover.base.jpg").unlink(missing_ok=True)
    rec.update({
        "status": "ready" if item.get("status") == "ready" else "needs_review",
        "video": mp4.name, "cover": cover.name, "subtitles": ass.name,
        "duration_sec": duration, "width": C.WIDTH, "height": C.HEIGHT, "fps": C.FPS,
        "shots": len(shots), "images_generated": len(shots), "visual_variant": "toon", "image_provider": "toon",
        "engine": "toon", "graphics": sum(1 for s in shots if (s.get("anim") or {}).get("graphic")),
        "anim_filled": sum(1 for s in shots if s.get("anim")),
        "planner": plan_via, "caption_chunks": len(chunks), "audio": info,
        "post": {k: script.get(k) for k in ("title", "caption", "hashtags", "disclaimer")},
        "render_sec": round(time.time() - t0, 1),
        "shot_list": [{k: s.get(k) for k in ("index", "start", "end", "text", "scene", "anim", "toon", "camera", "transition_in")}
                      for s in shots],
    })
    (out_dir / f"slot-{slot}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False))
    log(f"[slot {slot}] pronto: {mp4} ({rec['render_sec']}s)")
    return rec


def make_video_traco(rec, item, ndir, script, out_dir, shots, plan_via, words, beats, characters, voice, duration, t0, log):
    """Estilo pedido pelo the owner em 2026-12-01: ilustrações paradas de bonecos (traco) com zoom lento, legenda e narração."""
    import traco_engine as TR
    slot = item["slot"]
    for s in shots:
        s.setdefault("text", "")
    chunks = captions.chunk_words(words, beats)
    ass = out_dir / f"slot-{slot}.ass"
    ass.write_text(captions.to_ass(chunks))
    mix_path = out_dir / f"slot-{slot}.mix.wav"
    mix_info = audio.mix(voice, duration, [], f"{out_dir.name}|{item.get('title')}|{slot}", mix_path)
    mp4 = out_dir / f"slot-{slot}.mp4"
    tmp = out_dir / f"slot-{slot}.rendering.mp4"
    info = TR.render(shots, out_dir / f"slot-{slot}.plan.json", characters, duration, ass, mix_path, tmp, log=log)
    tmp.replace(mp4)
    mix_path.unlink(missing_ok=True)
    cs = next((s for s in shots if (s.get("anim") or {}).get("graphic") and s["start"] < 15), shots[0])
    cover = out_dir / f"slot-{slot}.cover.jpg"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{min(cs['start'] + 1.0, cs['end'] - 0.05):.2f}", "-i", str(mp4),
                    "-frames:v", "1", "-q:v", "2", str(cover)], check=False)
    cover.with_name(f"slot-{slot}.cover.base.jpg").unlink(missing_ok=True)
    rec.update({
        "status": "ready" if item.get("status") == "ready" else "needs_review",
        "video": mp4.name, "cover": cover.name, "subtitles": ass.name,
        "duration_sec": duration, "width": C.WIDTH, "height": C.HEIGHT, "fps": C.FPS,
        "shots": len(shots), "images_generated": len(shots), "visual_variant": info.get("estilo", "traco"),
        "image_provider": "traco", "engine": "traco", "estilo": info.get("estilo", "traco"), "graphics": sum(1 for s in shots if (s.get("anim") or {}).get("graphic")),
        "anim_filled": sum(1 for s in shots if s.get("anim")),
        "planner": plan_via, "caption_chunks": len(chunks), "audio": {**mix_info, **info},
        "post": {k: script.get(k) for k in ("title", "caption", "hashtags", "disclaimer")},
        "render_sec": round(time.time() - t0, 1),
        "shot_list": [{k: s.get(k) for k in ("index", "start", "end", "text", "scene", "anim", "traco", "camera", "transition_in")}
                      for s in shots],
    })
    (out_dir / f"slot-{slot}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False))
    log(f"[slot {slot}] pronto: {mp4} ({rec['render_sec']}s)")
    return rec


def make_video_anim(rec, item, ndir, script, out_dir, shots, plan_via, words, beats, characters, voice, duration, t0, log):
    """Motor 2D animado: personagens que se mexem, cenários claros, gráficos explicativos (números, contas, barras)."""
    from anim import render_video as RV
    slot = item["slot"]
    key = f"{ndir.name}|{slot}|{rec['title']}"
    variant = pick_variant(key, "anim")
    log(f"[slot {slot}] motor anim, paleta: {variant}")
    from anim.shot import from_old_spec, auto_anim
    names = [c.get("name") for c in characters or []]
    for s in shots:
        s.setdefault("text", "")
        if not isinstance(s.get("anim"), dict):     # plano antigo ou sem spec: converte (fica gravado no shot_list)
            s["anim"] = from_old_spec(s["spec"], s["text"], s["index"]) if s.get("spec") else auto_anim(s, beats, names)
            s["anim_auto"] = True
    chunks = captions.chunk_words(words, beats)
    ass = out_dir / f"slot-{slot}.ass"
    ass.write_text(captions.to_ass(chunks))
    whooshes = [s["start"] for s in shots if s.get("transition_in", "cut").startswith("whip")]
    mix_path = out_dir / f"slot-{slot}.mix.wav"
    mix_info = audio.mix(voice, duration, whooshes, f"{out_dir.name}|{item.get('title')}|{slot}", mix_path)
    mp4 = out_dir / f"slot-{slot}.mp4"
    tmp = out_dir / f"slot-{slot}.rendering.mp4"
    RV.render(shots, characters, duration, ass, mix_path, tmp, variant, key, log=log)
    tmp.replace(mp4)
    mix_path.unlink(missing_ok=True)
    # capa: o quadro mais "explicativo" do começo (primeira tomada com gráfico nos primeiros 15 s, senão a 1a)
    from PIL import Image
    cs = next((s for s in shots if s.get("anim", {}).get("graphic") and s["start"] < 15), shots[0])
    cover = out_dir / f"slot-{slot}.cover.jpg"
    Image.fromarray(RV.still(shots, characters, variant, key, min(cs["start"] + 1.2, cs["end"] - 0.05))).save(cover, quality=95)
    cover.with_name(f"slot-{slot}.cover.base.jpg").unlink(missing_ok=True)
    n_graphics = sum(1 for s in shots if (s.get("anim") or {}).get("graphic"))
    rec.update({
        "status": "ready" if item.get("status") == "ready" else "needs_review",
        "video": mp4.name, "cover": cover.name, "subtitles": ass.name,
        "duration_sec": duration, "width": C.WIDTH, "height": C.HEIGHT, "fps": C.FPS,
        "shots": len(shots), "images_generated": len(shots), "visual_variant": variant, "image_provider": "anim2d",
        "engine": "anim2d", "graphics": n_graphics, "anim_filled": sum(1 for s in shots if s.get("anim")),
        "planner": plan_via, "caption_chunks": len(chunks), "audio": mix_info,
        "post": {k: script.get(k) for k in ("title", "caption", "hashtags", "disclaimer")},
        "render_sec": round(time.time() - t0, 1),
        "shot_list": [{k: s.get(k) for k in ("index", "start", "end", "text", "scene", "anim", "spec", "camera", "transition_in")}
                      for s in shots],
    })
    (out_dir / f"slot-{slot}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False))
    log(f"[slot {slot}] pronto: {mp4} ({rec['render_sec']}s)")
    return rec


def _done_slots(out_dir: Path) -> set:
    try:
        m = json.loads((out_dir / "manifest.json").read_text())
    except Exception:  # noqa: BLE001
        return set()
    return {it["slot"] for it in m.get("items", []) if it.get("status") in ("ready", "needs_review")
            and (out_dir / f"slot-{it['slot']}.mp4").exists()}


def run_day(date: str, slot: int | None, narration_dir: Path | None, out_root: Path, provider: str | None,
            use_claude: bool | None, allow_short: bool, plan_only: bool = False, force: bool = False) -> dict:
    ndir, manifest, scripts = inputs.load_day(date, narration_dir)
    out_dir = out_root / date
    results = []
    use_claims = not plan_only and narration_dir is None      # demo/testes não reservam nada
    done = _done_slots(out_dir) if (slot is None and not force and not plan_only) else set()
    me = claims.worker_id()
    for item in manifest["items"]:
        if slot is not None and item["slot"] != slot:
            continue
        if item["slot"] in done:          # dia inteiro: não refaz o que já está pronto (outro criador pode ter feito)
            print(f"[slot {item['slot']}] já pronto, pulando (use --slot N ou --force para refazer)")
            continue
        if use_claims and not claims.acquire(date, item["slot"], me):
            h = claims.holder(date, item["slot"]) or {}
            print(f"[slot {item['slot']}] reservado por {h.get('worker', 'outro criador')}, pulando")
            continue
        if use_claims and slot is None and item["slot"] in _done_slots(out_dir):   # ficou pronto enquanto esperava
            claims.release(date, item["slot"], me)
            continue
        script = inputs.find_script(scripts, item["slot"], item.get("title", ""))
        try:
            if use_claims:
                with claims.Heartbeat(date, item["slot"]):
                    rec = make_video(item, ndir, script, out_dir, provider, use_claude, allow_short, plan_only)
            else:
                rec = make_video(item, ndir, script, out_dir, provider, use_claude, allow_short, plan_only)
            rec["rendered_by"] = me
            results.append(rec)
        except Exception as e:  # noqa: BLE001 - um vídeo com erro não derruba os outros
            results.append({"slot": item["slot"], "status": "failed", "notes": [repr(e)], "rendered_by": me})
            print(f"[slot {item['slot']}] ERRO: {e!r}")
        if not plan_only:
            _save_manifest(out_dir, ndir, manifest, [results[-1]])      # grava a cada slot, mesclando com os outros
        if use_claims:
            claims.release(date, item["slot"], me)
    day = {"schema_version": "1.0", "agent": "video_creator", "date": date,
           "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "narration_manifest": str(ndir / "manifest.json"), "mock": bool(manifest.get("mock")), "items": results}
    out_dir.mkdir(parents=True, exist_ok=True)
    return day


def _save_manifest(out_dir: Path, ndir: Path, manifest: dict, results: list) -> None:
    """Mescla os slots deste processo no manifest do dia, sob trava: o outro criador grava o mesmo arquivo."""
    out_dir.mkdir(parents=True, exist_ok=True)
    mf = out_dir / "manifest.json"
    with claims.locked(f"manifest-{out_dir.name}"):
        old = {}
        if mf.exists():
            try:
                old = {it["slot"]: it for it in json.loads(mf.read_text()).get("items", [])}
            except Exception as e:  # noqa: BLE001
                print(f"[manifest] não consegui ler o anterior ({e!r}); gravando só os slots novos")
        for it in results:
            prev = old.get(it["slot"])
            if prev and prev.get("status") in USABLE and it.get("status") not in USABLE and \
                    (out_dir / f"slot-{it['slot']}.mp4").exists() and it.get("status") != "failed":
                continue                  # um "skipped"/"too_short" não apaga um vídeo pronto
            old[it["slot"]] = it
        day = {"schema_version": "1.0", "agent": "video_creator", "date": out_dir.name,
               "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "narration_manifest": str(ndir / "manifest.json"), "mock": bool(manifest.get("mock")),
               "items": [old[k] for k in sorted(old)]}
        claims.write_atomic(mf, json.dumps(day, indent=2, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--slot", type=int)
    ap.add_argument("--narration-dir", type=Path)
    ap.add_argument("--out-dir", type=Path, default=C.VIDEOS_DIR)
    ap.add_argument("--provider", choices=["placeholder", "openai"])
    ap.add_argument("--no-claude", action="store_true")
    ap.add_argument("--allow-short", action="store_true", help="só para testes: renderiza mesmo abaixo de 60 s")
    ap.add_argument("--plan-only", action="store_true",
                    help="só escreve slot-N.plan.json (cenas vazias) para a sessão agendada preencher")
    ap.add_argument("--demo", action="store_true", help="usa fixtures/demo (narração de teste)")
    ap.add_argument("--worker", help="nome deste criador (criador-1, criador-2...); padrão: $VIDEO_WORKER")
    ap.add_argument("--force", action="store_true", help="dia inteiro: refaz também os slots já prontos")
    a = ap.parse_args()
    if a.worker:
        import os
        os.environ["VIDEO_WORKER"] = a.worker
    if a.demo:
        a.narration_dir = C.BASE_DIR / "fixtures" / "demo"
        a.date = a.date or "demo"
        a.allow_short = True
    if not a.date:
        a.date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    day = run_day(a.date, a.slot, a.narration_dir, a.out_dir, a.provider, False if a.no_claude else None, a.allow_short,
                  a.plan_only, a.force)
    for r in day["items"]:
        print(f"slot {r['slot']}: {r['status']} {r.get('video', '')} {'; '.join(r.get('notes', []))}")


if __name__ == "__main__":
    main()
