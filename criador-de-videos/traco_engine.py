"""Motor "traco" (pedido do the owner em 2026-12-01): ilustrações PARADAS de bonecos, desenhadas por código (skia, CPU),
uma a cada ~3-4 s, com zoom lento. Nada de boneco animado. O desenho é o pacote traco/; aqui fica a ponte:
plano (slot-N.plan.json, campo `traco` por tomada) -> 1 still por tomada -> zoom lento + legenda + áudio -> mp4.
"""
from __future__ import annotations
import json, os, re, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import config as C  # noqa: E402

ZOOM = 1.25                      # o still é desenhado 25% maior que o quadro: sobra para o zoom/pan
SW, SH = int(C.WIDTH * ZOOM), int(C.HEIGHT * ZOOM)
CANAL = os.environ.get("TRACO_CANAL", "c2")   # chave do rodízio de estilos (traco/estilos.py OFFSET)
MOVES = ["in", "out", "in_left", "out", "in_right", "in", "pan_up", "out"]
_MONEY = re.compile(r"\$|%|¢|/mo|/yr")


def _label_for(words: str, first: bool, hook: str) -> dict | None:
    import toon_engine as TE
    g = TE.fix_graphic(TE.graphic_from_words(words))
    if g:
        to = g["to"]
        num = f"{to:,.0f}" if float(to) == int(to) and abs(to) >= 1000 and not (1900 <= to <= 2100 and not g.get("prefix")) \
            else (f"{to:g}")
        txt = f"{g.get('prefix', '')}{num}{g.get('suffix', '')}"
        return {"text": txt[:28], "style": "money" if _MONEY.search(txt) else "yellow"}
    if first and hook:
        return {"text": hook[:28], "style": "yellow"}
    return None


def as_anim(t: dict) -> dict:
    """Resumo no formato que o QA já mede."""
    lab = t.get("label")
    return {"env": t.get("scene"), "framing": t.get("framing"), "camera": "slow zoom",
            "actors": [{"name": a.get("name"), "pose": a.get("pose"), "expr": a.get("expr")} for a in t.get("actors") or []],
            "props": [{"kind": p.get("type"), "label": ""} for p in t.get("props") or [] if isinstance(p, dict)]
                     + [{"kind": a["item"], "label": ""} for a in t.get("actors") or [] if a.get("item")],
            "graphic": {"type": "label", "text": lab["text"]} if lab else None,
            "fx": [{"kind": f} for f in t.get("fx") or []]}


def scene_line(t: dict) -> str:
    who = " and ".join(f"{a.get('name')} ({a.get('expr')} face, '{a.get('pose')}' pose"
                       + (f", holding {a['item']}" if a.get("item") else "") + ")" for a in t.get("actors") or [])
    lab = t.get("label")
    return (f"still illustration, {t.get('framing', 'wide')} shot, {t.get('scene')} ({t.get('time', 'day')}): stickman {who}"
            + (f"; props: {', '.join(p.get('type', '') for p in t['props'] if isinstance(p, dict))}" if t.get("props") else "")
            + (f"; label at the top: \"{lab['text']}\"" if lab else "") + "; slow zoom; captions at 70% height")


def apply_to_plan(plan_file: Path, ask_json=None, log=print) -> bool:
    """Escreve o desenho de cada tomada no plano. ask_json(system, user) = Gemini; None = só regras de palavras-chave."""
    from traco.auto import direct
    plan = json.loads(plan_file.read_text())
    beats = plan.get("beats") or []
    chars = plan.get("characters") or []
    rows = [{"say": s.get("words", ""), "scene": (beats[s["beat"]].get("visual_idea", "") if s.get("beat", 0) < len(beats) else "")}
            for s in plan["shots"]]
    fell = []
    ask = (lambda system, user: ask_json(system + "\n- Use at least 4 different scenes across the whole video.", user)) if ask_json else None
    drawn = direct(rows, chars, ask, log=lambda m: (fell.append(m), log(m)))
    hook = ""
    for b in beats[:1]:
        hook = str(b.get("on_screen_text") or "")
    prev = None
    for i, (s, t) in enumerate(zip(plan["shots"], drawn)):
        t = {k: v for k, v in t.items() if v not in (None, [], "")}
        lab = _label_for(s.get("words", ""), i == 0, hook)
        if lab:
            t["label"] = lab
        # nunca duas ilustrações idênticas seguidas
        sig = json.dumps({k: t.get(k) for k in ("scene", "framing", "actors")}, sort_keys=True)
        if sig == prev:
            t["framing"] = {"wide": "medium", "medium": "close", "close": "wide"}.get(t.get("framing"), "medium")
        prev = json.dumps({k: t.get(k) for k in ("scene", "framing", "actors")}, sort_keys=True)
        s["traco"], s["anim"], s["scene"] = t, as_anim(t), scene_line(t)
    # variedade: pelo menos 4 lugares por vídeo (regra do QA). Números vão para o "studio"; o fecho muda de lugar.
    ts = [s["traco"] for s in plan["shots"]]
    def places():
        return {t.get("scene") for t in ts}
    for t in ts[1:]:
        if len(places()) >= 4:
            break
        if t.get("label") and t.get("scene") != "studio":
            t["scene"] = "studio"
    extra = [x for x in ("street", "park", "cafe", "office") if x not in places()]
    k = len(ts)
    while len(places()) < 4 and extra and k > 2:
        nxt, k0 = extra.pop(0), max(1, k - max(2, len(ts) // 6))
        for t in ts[k0:k]:
            t["scene"] = nxt
        k = k0
    for s in plan["shots"]:
        s["anim"], s["scene"] = as_anim(s["traco"]), scene_line(s["traco"])
    plan["engine"] = "traco"
    plan_file.write_text(json.dumps(plan, ensure_ascii=False, indent=1))
    return not fell


def style_for(day_dir: Path, slot_mp4: Path | None = None) -> str:
    """Estilo visual do dia (rodízio a cada 3 dias, traco/estilos.py). Um dia que já tem vídeo pronto mantém o estilo
    dele (refazer um slot não mistura estilos no mesmo dia; vídeos de antes do rodízio = traco)."""
    from traco import estilos
    for f in sorted(day_dir.glob("slot-*.json")):
        if f.name.endswith(".plan.json") or (slot_mp4 is not None and f.stem == slot_mp4.stem.split(".")[0]):
            continue
        try:
            j = json.loads(f.read_text())
        except Exception:  # noqa: BLE001
            continue
        if j.get("engine") == "traco" and j.get("video"):
            return j.get("estilo") or "traco"
    try:
        return estilos.do_dia(day_dir.name, CANAL)
    except ValueError:
        return "traco"


def caption_style(ass_text: str, estilo: str = "traco") -> str:
    """Legenda: MAIÚSCULAS, 1-3 palavras; fonte e cores do estilo do dia (traco = Anton amarela, a da amostra aprovada)."""
    from traco import estilos
    out = []
    for line in ass_text.splitlines():
        if line.startswith("Style: Cap,"):
            line = estilos.legenda_ass(estilo)
        elif line.startswith("Dialogue:"):
            head, text = line.rsplit(",,", 1) if ",," in line else (line, "")
            i = text.rfind("}") + 1 if text.startswith("{") else 0
            first = text.find("}") + 1
            body = re.sub(r"\{[^}]*\}", "", text[first:])
            line = f"{head},,{text[:first]}{body.upper()}"
        out.append(line)
    return "\n".join(out) + "\n"


def _box(move: str, p: float) -> tuple:
    """Janela (em px do still) no instante p (0..1). Zoom lento e linear, no máximo ~9% por tomada."""
    if move == "punch":                                    # gancho: aproximação rápida no começo (freia no fim)
        z = 1.0 + 0.14 * (1 - (1 - min(1.0, p * 1.6)) ** 3)
        w, h = SW * 0.98 / z, SH * 0.98 / z
        return (SW / 2 - w / 2, SH / 2 - h / 2, SW / 2 + w / 2, SH / 2 + h / 2)
    z0, z1 = {"in": (1.0, 1.09), "out": (1.09, 1.0), "in_left": (1.0, 1.08), "in_right": (1.0, 1.08),
              "pan_up": (1.06, 1.06)}[move]
    z = z0 + (z1 - z0) * p
    w, h = SW * 0.98 / z, SH * 0.98 / z                      # z=1 mostra 98% do still
    cx, cy = SW / 2, SH / 2
    if move == "in_left":
        cx -= SW * 0.012 * p
    elif move == "in_right":
        cx += SW * 0.012 * p
    elif move == "pan_up":
        cy += SH * 0.016 * (0.5 - p)
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def render(shots: list[dict], plan_file: Path, characters: list, duration: float, ass: Path, audio_path: Path,
           out_mp4: Path, log=print) -> dict:
    from PIL import Image
    from traco import render_still, estilos
    from traco.auto import looks_from_cast
    estilo = estilos.usar(style_for(out_mp4.parent, out_mp4))
    log(f"[traco] estilo do dia {out_mp4.parent.name}: {estilo}")
    plan = json.loads(plan_file.read_text()) if plan_file.exists() else {}
    if len(plan.get("shots") or []) != len(shots) or not all(isinstance(s.get("traco"), dict) for s in plan.get("shots") or []):
        apply_to_plan(plan_file, None, log)
        plan = json.loads(plan_file.read_text())
        log("[traco] plano sem desenho do LLM: usando as regras automáticas")
    by = {s["index"]: s for s in plan["shots"]}
    cast = looks_from_cast(characters or plan.get("characters") or [])
    sdir = out_mp4.parent / f".stills-{out_mp4.stem}"
    sdir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    stills = []
    for s in shots:
        p = by[s["index"]]
        s["traco"], s["anim"], s["scene"] = p["traco"], p["anim"], p["scene"]
        f = sdir / f"{s['index']:03d}.jpg"
        render_still(p["traco"], str(f), SW, SH, cast, seed=s["index"])
        stills.append(f)
    # gancho dos 2 primeiros segundos (no TikTok a média assiste 5-10 s): a 1ª tomada entra com aproximação rápida
    # e, se for longa, corta em ~1,1 s para um close do protagonista na mesma cena (movimento + corte cedo)
    hook2 = None
    if shots and shots[0]["end"] - shots[0]["start"] > 1.6:
        tb = dict(by[shots[0]["index"]]["traco"])
        if tb.get("actors"):
            tb["framing"] = "medium" if tb.get("framing") == "close" else "close"
            hook2 = sdir / "000-gancho.jpg"
            try:
                render_still(tb, str(hook2), SW, SH, cast, seed=shots[0]["index"] + 7)
            except Exception as e:  # noqa: BLE001
                log(f"[traco] close do gancho falhou ({str(e)[:80]}); segue sem o corte")
                hook2 = None
    # movimento real dentro de cada tomada (movimento.py): em vez de uma imagem parada, uma sequência curta de desenhos
    mov = {}
    try:
        import movimento
        if movimento.ligado():
            tm = time.time()
            movimento.novo_video()
            for k, s in enumerate(shots):
                seq = movimento.sequencia(lambda q, f, i=s["index"]: render_still(q, f, SW, SH, cast, seed=i),
                                          by[s["index"]]["traco"], s["end"] - s["start"], str(sdir / f"{s['index']:03d}"), log)
                if seq:
                    mov[str(stills[k])] = seq
            log(f"[traco] movimento em {len(mov)}/{len(shots)} tomadas ({time.time() - tm:.0f}s)")
    except Exception as e:  # noqa: BLE001 - sem movimento o vídeo sai como antes
        log(f"[traco] movimento desligado nesta rodada ({type(e).__name__}: {str(e)[:80]})")
        mov = {}
    x = C.X264
    cap = out_mp4.parent / f".{out_mp4.stem}.cap.ass"
    cap.write_text(caption_style(ass.read_text(), estilo))
    vf = (f"ass={cap.as_posix()}:fontsdir={(HERE / 'traco' / 'fonts').as_posix()},scale=out_color_matrix=bt709:out_range=tv,format=yuv420p")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{C.WIDTH}x{C.HEIGHT}", "-r", str(C.FPS),
           "-i", "-", "-i", str(audio_path), "-vf", vf, "-c:v", "libx264", "-preset", os.environ.get("ANIM_X264_PRESET", "medium"),
           "-crf", "17", "-profile:v", x["profile"], "-level", x["level"], "-tune", "animation", "-pix_fmt", x["pix_fmt"],
           "-g", str(C.FPS * 2), "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
           "-c:a", "aac", "-b:a", C.AUDIO_BITRATE, "-ar", str(C.AUDIO_RATE), "-movflags", "+faststart", "-t", f"{duration:.3f}",
           str(out_mp4)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    nframes = int(round(duration * C.FPS))
    try:
        fi = 0
        try:
            import cv2, numpy as np
        except ImportError:
            cv2 = None
        segs = []
        for k, s in enumerate(shots):
            a = int(round(s["start"] * C.FPS))
            b = nframes if k == len(shots) - 1 else int(round(s["end"] * C.FPS))
            if k == 0 and hook2 is not None:
                cut = a + int(round(min(1.1, (s["end"] - s["start"]) * 0.5) * C.FPS))
                segs += [(stills[0], a, cut, "punch"), (hook2, cut, b, "in")]
            else:
                segs.append((stills[k], a, b, "punch" if k == 0 else MOVES[(k + len(shots)) % len(MOVES)]))
        for still, a, b, move in segs:
            _src = still
            _seq, _cur = mov.get(str(_src)), None
            n = max(1, b - a)
            while fi < b:
                p = (fi - a) / n
                _f = movimento.no_instante(_seq, (fi - a) / C.FPS) if _seq else _src
                if _f != _cur:
                    im = Image.open(_f).convert("RGB")
                    arr = np.asarray(im) if cv2 else None
                    _cur = _f
                x0, y0, x1, y1 = _box(move, p)
                if cv2:
                    M = np.float32([[(x1 - x0) / C.WIDTH, 0, x0], [0, (y1 - y0) / C.HEIGHT, y0]])
                    proc.stdin.write(cv2.warpAffine(arr, M, (C.WIDTH, C.HEIGHT),
                                                    flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP).tobytes())
                else:
                    proc.stdin.write(im.transform((C.WIDTH, C.HEIGHT), Image.EXTENT, (x0, y0, x1, y1), Image.BILINEAR).tobytes())
                fi += 1
    finally:
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0 or not out_mp4.exists():
        raise RuntimeError(f"ffmpeg falhou (código {rc})")
    import shutil
    shutil.rmtree(sdir, ignore_errors=True)
    cap.unlink(missing_ok=True)
    log(f"[traco] {out_mp4.name}: {len(shots)} ilustrações ({estilo}) em {time.time() - t0:.0f}s")
    estilos.usar("traco")
    return {"movimento": len(mov), "stills": len(shots), "estilo": estilo}
