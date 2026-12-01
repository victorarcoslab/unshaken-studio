"""Motor "toon" (estilo aprovado pelo the owner em 2026-11-30): bonecos palito sobre fundos ilustrados, cortes rápidos,
legenda amarela palavra a palavra. O render é o toon/toon.py; aqui fica a ponte com o pipeline:
plano (slot-N.plan.json com `toon` por tomada) -> cenas.json -> toon.py -> mp4 + slot-N.json no formato de sempre.
"""
from __future__ import annotations
import json, os, random, re, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).parent
TOON = HERE / "toon"
SCENES = ["kitchen", "living_room", "office", "bank", "street", "supermarket", "car_dealer", "bedroom", "restaurant", "park"]
EXPR = ["normal", "smile", "happy", "angry", "shout", "shock", "sad", "smug", "think", "doubt", "love"]
POSE = ["down", "open", "hips", "wave", "point", "think", "cheer", "shrug", "facepalm", "hold", "count"]
PROP = ["bowl", "cash", "phone"]
HAIR = ["strokes", "spiky", "curl", "none"]
TIES = [[46, 170, 90], [220, 60, 60], [150, 80, 220], [50, 110, 220], [240, 140, 40]]
_NUMW = re.compile(r"\$\s?([\d][\d,\.]*)\s*(k|m|million|billion|thousand)?|([\d][\d,\.]*)\s?(%|percent)", re.I)

INSTRUCTIONS = """You are the shot designer of channel 1, a finance/entrepreneurship YouTube Shorts channel drawn as a
stickman cartoon (round white heads, very expressive faces) on illustrated backgrounds, with fast cuts.
You get the narration already cut into shots (exact words, do not change them). Design the whole video.
Answer with ONLY this JSON:
{"hook": "max 60 characters, teases the payoff, shown in a yellow box in the first 2 s",
 "chars": {"NAME": {"hair": "strokes|spiky|curl|none", "tie": [r,g,b], "glasses": true|false, "mustache": true|false}},
 "shots": [{"index": 0, "line": "one human-readable line of what we see",
            "scene": "...", "place": {"NAME": [x, facing]}, "cam": "wide" or "close:NAME", "focus": "NAME",
            "expr": {"NAME": "..."}, "pose": {"NAME": "..."}, "prop": {"NAME": "..."},
            "graphic": {"type": "counter", "to": 2000000, "prefix": "$", "suffix": "/yr"}}]}
Rules:
- One entry per shot, same index and order as given. 1 to 3 characters for the whole video (UPPERCASE first names,
  taken from the story), told apart by hair / tie colour / glasses / mustache.
- place: x from 0 to 1 and facing 1 (looks right) or -1 (looks left). One character: [0.5, 1]. Two: left at
  [0.27, 1], right at [0.73, -1]. Never closer than 0.4. Only characters in "place" appear in the shot.
- scene: one of the locations listed for this video (from kitchen, living_room, office, bank, street, supermarket,
  car_dealer, bedroom, restaurant, park). Use all of this video's locations, change scene when the story changes place or time, and never keep
  the same scene for more than 4 shots in a row.
- Characters ACT the sentence literally and never just stand: pick expr from [normal, smile, happy, angry, shout,
  shock, sad, smug, think, doubt, love] and pose from [open, hips, wave, point, think, cheer, shrug, facepalm, hold,
  count, down] that show the emotion (shock when surprising, cheer/happy when winning, sad/shrug/facepalm when losing,
  think when asking, smug when clever, point/count when explaining). Avoid "down" and "normal". Change pose or expr
  from one shot to the next.
- prop (optional) from [cash, phone, bowl] when the words mention money in hand, a phone/app/call, or food.
- "line" describes the PICTURE (who does what, where), never a copy of the words.
- graphic: EVERY shot whose words say a money amount, price, percentage, count or year, in digits OR spelled out
  ("two groups", "ten cents", "five-dollar", "half", "double"), gets a counter with that exact number. "to" is a plain number; "prefix" is "$" or empty; "suffix" is only one of "%", "x", "\u00a2", "/mo",
  "/yr", "/day", " years", " months", " days" or empty (never other words). Cents are {"to": 10, "suffix": "\u00a2"}.
  Skip the counter for "one" and for ordinals/steps ("stop one", "first"). No graphic otherwise.
- The FIRST shot must be striking: a close-up with shock/shout/happy and, if the words have a number, its counter.
- cam: mostly "wide" when two characters interact, "close:NAME" for reactions and punchlines."""


def _day_slot(path) -> tuple[str, int]:
    m = re.search(r"(\d{4}-\d{2}-\d{2}).*?slot-(\d+)", str(path).replace("\\", "/"))
    return (m.group(1), int(m.group(2))) if m else ("", 1)


def home_scenes(day: str, slot: int) -> list[str]:
    """Cada vídeo do dia tem os SEUS 4 cenários (a ordem gira a cada dia): dois vídeos do mesmo dia nunca ficam
    com a mesma cara, e vídeos vizinhos só dividem 2 cenários (que entram espelhados, ver _video_bgs)."""
    perm = SCENES[:]
    random.Random("cenarios-" + day).shuffle(perm)
    k = 2 * ((slot - 1) % 5)
    return [perm[(k + j) % len(perm)] for j in range(4)]


_GRADES = [(1.0, 1.0, 1.0), (1.06, 1.0, 0.9), (0.92, 0.98, 1.08), (1.05, 0.94, 0.98), (0.96, 1.04, 0.95)]


def _video_bgs(used: set, day: str, slot: int, outdir: Path) -> dict:
    """Variação honesta dos fundos por vídeo: espelhado ou não, enquadramento deslocado e um tom de luz próprio."""
    from PIL import Image
    outdir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(f"fundo-{day}-{slot}")
    grade = _GRADES[(slot - 1 + sum(map(ord, day))) % len(_GRADES)]
    out = {}
    for name in sorted(used):
        im = Image.open(TOON / "bg" / f"{name}.png").convert("RGB")
        if (slot + SCENES.index(name) + sum(map(ord, day))) % 2:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        w, h = im.size
        cw = int(w * rng.uniform(0.86, 0.93))
        x0 = rng.randrange(0, w - cw + 1)
        im = im.crop((x0, 0, x0 + cw, h)).resize((w, h), Image.LANCZOS)
        r, g, b = im.split()
        im = Image.merge("RGB", [c.point(lambda v, m=m: min(255, int(v * m))) for c, m in zip((r, g, b), grade)])
        f = outdir / f"{name}.png"
        im.save(f)
        out[name] = {"bg": str(f.resolve())}
    return out


def auto_shot(i: int, words: str, names: list[str], rng: random.Random, home: list[str] | None = None) -> dict:
    """Palpite sem LLM, para a produção nunca parar."""
    n = names[i % len(names)] if i % 3 == 2 and len(names) > 1 else names[0]
    sh = {"scene": (home or SCENES)[(i // 4 + (0 if home else rng.randrange(3))) % len(home or SCENES)], "place": {n: [0.5, 1]},
          "cam": "wide" if i % 2 else f"close:{n}", "focus": n,
          "expr": {n: rng.choice(["smile", "shock", "think", "happy", "doubt", "smug"])},
          "pose": {n: rng.choice(["open", "point", "think", "shrug", "cheer", "hips", "count"])}}
    g = graphic_from_words(words)
    if g:
        sh["graphic"] = g
    return sh


_SPELL = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
          "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
          "eighty": 80, "ninety": 90, "hundred": 100, "thousand": 1000, "million": 1000000, "billion": 1000000000,
          "half": 50, "double": 2, "triple": 3}


def graphic_from_words(words: str) -> dict | None:
    m = _NUMW.search(words or "")
    if not m:
        toks = re.findall(r"[a-z]+|\d[\d,\.]*", (words or "").lower())
        for i, t in enumerate(toks):
            if t[0].isdigit():
                try:
                    v = float(t.replace(",", "").rstrip("."))
                except ValueError:
                    continue
                return {"type": "counter", "to": int(v) if v == int(v) else v, "prefix": "", "suffix": ""}
            if t in _SPELL:
                v, nxt = _SPELL[t], toks[i + 1] if i + 1 < len(toks) else ""
                if nxt in ("hundred", "thousand", "million", "billion") and v < 100:
                    v *= _SPELL[nxt]; nxt = toks[i + 2] if i + 2 < len(toks) else ""
                suf = {"half": "%", "double": "x", "triple": "x"}.get(t) or ("%" if nxt == "percent" else
                      "\u00a2" if nxt in ("cent", "cents") else "")
                return {"type": "counter", "to": v, "prefix": "$" if nxt in ("dollar", "dollars", "bucks") else "", "suffix": suf}
        return None
    try:
        if m.group(1):
            v = float(m.group(1).replace(",", "").rstrip("."))
            mult = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "billion": 1e9}.get((m.group(2) or "").lower(), 1)
            return {"type": "counter", "to": int(v * mult) if v * mult >= 10 else v * mult, "prefix": "$", "suffix": ""}
        v = float(m.group(3).replace(",", "").rstrip("."))
        return {"type": "counter", "to": int(v) if v == int(v) else v, "prefix": "", "suffix": "%"}
    except ValueError:
        return None


_SUFFIX = re.compile(r"^(%|x|\u00a2|k|m|b|\+|/(yr|year|mo|month|wk|week|day|hr|hour)|\s?(years?|months?|weeks?|days?|hours?|x))$", re.I)


def fix_graphic(gr) -> dict | None:
    """Só contadores que fazem sentido na tela: dinheiro, porcentagem, multiplicador, prazo ou número grande."""
    if not isinstance(gr, dict) or isinstance(gr.get("to"), bool) or not isinstance(gr.get("to"), (int, float)):
        return None
    to, pre, suf = gr["to"], str(gr.get("prefix", "")).strip(), str(gr.get("suffix", ""))
    pre = pre if pre in ("$", "+", "-", "~", "+$", "-$") else ""
    suf = suf if _SUFFIX.match(suf.strip()) else ""
    if "$" in pre and 0 < to < 1:                      # "$0.1" -> "10¢"
        to, pre, suf = round(to * 100), "", "\u00a2"
    if not pre and not suf and to < 100 and not (isinstance(to, int) and 2 <= to <= 99):
        return None
    if to == int(to):
        to = int(to)
    if to <= 1 and suf.strip() not in ("%", "x") and "$" not in pre:
        return None                                    # "1 swipe", "one store": não é número para contador
    return {"type": "counter", "to": to, "prefix": pre, "suffix": suf}


def clean(design: dict, shots: list[dict], title: str, home: list[str] | None = None) -> dict:
    """Valida o que o LLM escreveu; tudo que for inválido vira um valor seguro. Devolve {hook, chars, shots{index: toon}}."""
    rng = random.Random(title)
    chars = {}
    for k, v in list((design.get("chars") or {}).items())[:3]:
        v = v if isinstance(v, dict) else {}
        tie = v.get("tie") if isinstance(v.get("tie"), list) and len(v.get("tie")) == 3 else TIES[len(chars) % len(TIES)]
        chars[str(k).upper()[:14]] = {"hair": v.get("hair") if v.get("hair") in HAIR else HAIR[len(chars) % 3],
                                      "tie": [int(max(0, min(255, c))) for c in tie],
                                      "glasses": bool(v.get("glasses")), "mustache": bool(v.get("mustache"))}
    if not chars:
        chars = {"ALEX": {"hair": "strokes", "tie": TIES[0], "glasses": False, "mustache": False}}
    names = list(chars)
    got = {s.get("index"): s for s in design.get("shots") or [] if isinstance(s, dict)}
    out = {}
    for s in shots:
        i, words = s["index"], s.get("text") or s.get("words") or ""
        g = got.get(i) or {}
        base = auto_shot(i, words, names, rng, home)
        if home and g.get("scene") in SCENES and g["scene"] not in home:
            g["scene"] = home[SCENES.index(g["scene"]) % len(home)]
        place = {str(n).upper(): p for n, p in (g.get("place") or {}).items()
                 if str(n).upper() in chars and isinstance(p, list) and len(p) == 2}
        if not place:
            t = {"scene": g.get("scene") if g.get("scene") in SCENES else base["scene"], **{k: base[k] for k in ("place", "cam", "focus", "expr", "pose")}}
        else:
            ps = sorted(place.items(), key=lambda kv: kv[1][0])
            if len(ps) == 1:
                place = {ps[0][0]: [0.5, 1 if ps[0][1][1] >= 0 else -1]}
            else:
                xs = [0.27, 0.73] if len(ps) == 2 else [0.18, 0.5, 0.82]
                place = {n: [xs[j], 1 if j == 0 else -1] for j, (n, _) in enumerate(ps[:3])}
            who = list(place)
            focus = str(g.get("focus", "")).upper()
            focus = focus if focus in place else who[0]
            cam = str(g.get("cam", "wide"))
            if cam.startswith("close:"):
                cam = "close:" + (cam.split(":", 1)[1].upper() if cam.split(":", 1)[1].upper() in place else focus)
            else:
                cam = "wide"
            up = lambda d: {str(k).upper(): v for k, v in (d or {}).items()} if isinstance(d, dict) else {}
            ex, po, pr = up(g.get("expr")), up(g.get("pose")), up(g.get("prop"))
            t = {"scene": g.get("scene") if g.get("scene") in SCENES else base["scene"], "place": place, "cam": cam, "focus": focus,
                 "expr": {n: ex.get(n) if ex.get(n) in EXPR else "smile" for n in who},
                 "pose": {n: po.get(n) if po.get(n) in POSE else "open" for n in who}}
            pr = {n: p for n, p in pr.items() if n in place and p in PROP}
            if pr:
                t["prop"] = pr
        gr = fix_graphic(g.get("graphic")) or fix_graphic(base.get("graphic"))
        if gr:
            t["graphic"] = gr
        t["line"] = str(g.get("line") or "").strip()[:160]
        out[i] = t
    out[shots[0]["index"]]["cam"] = "close:" + out[shots[0]["index"]]["focus"]
    return {"hook": str(design.get("hook") or title)[:60], "chars": chars, "shots": out}


def as_anim(t: dict) -> dict:
    """Resumo no formato que o QA já mede (cenários, ação, gráficos)."""
    return {"env": t["scene"], "framing": "close" if t["cam"].startswith("close") else "wide", "camera": t["cam"],
            "actors": [{"name": n, "pose": t["pose"].get(n), "expr": t["expr"].get(n), "x": p[0]} for n, p in t["place"].items()],
            "props": [{"kind": k, "label": ""} for k in (t.get("prop") or {}).values()],
            "graphic": t.get("graphic")}


def scene_line(t: dict, words: str) -> str:
    """O que REALMENTE é desenhado (o QA compara esta linha com o quadro): nada além do que o motor sabe fazer."""
    who = " and ".join(f"{n.title()} ({t['expr'].get(n)} face, '{t['pose'].get(n)}' pose"
                       + (f", holding {t['prop'][n]}" if (t.get("prop") or {}).get(n) else "") + ")" for n in t["place"])
    g = t.get("graphic")
    cam = "close-up" if t["cam"].startswith("close") else "wide shot"
    return (f"{cam} in the {t['scene'].replace('_', ' ')}: stickman {who}"
            + (f"; green counter rising to {g.get('prefix', '')}{g['to']}{g.get('suffix', '')}" if g else "")
            + "; yellow one-word captions")


def apply_to_plan(plan_file: Path, design: dict | None) -> None:
    """Grava o desenho (do LLM, ou o palpite automático se design=None) no plano: toon + anim (resumo) + scene."""
    plan = json.loads(plan_file.read_text())
    c = clean(design or {}, plan["shots"], plan.get("title", ""), home_scenes(*_day_slot(plan_file)))
    plan["toon"] = {"hook": c["hook"], "chars": c["chars"]}
    for s in plan["shots"]:
        t = c["shots"][s["index"]]
        s["toon"], s["anim"], s["scene"] = t, as_anim(t), scene_line(t, s.get("words", ""))
    # a 1a tomada sempre abre com a faixa amarela do gancho (título em destaque): conta como efeito para o QA
    plan["shots"][0]["anim"]["fx"] = [{"kind": "hook_title", "label": c["hook"]}]
    plan["engine"] = "toon"
    plan_file.write_text(json.dumps(plan, ensure_ascii=False, indent=1))


def pick_music(key: str) -> Path | None:
    tracks = sorted((HERE / "assets" / "music").glob("*.wav")) + sorted((HERE / "assets" / "music").glob("*.mp3"))
    return random.Random(key).choice(tracks) if tracks else None


def render(shots: list[dict], plan_file: Path, voice: Path, alignment: Path, out_mp4: Path, key: str, log=print) -> dict:
    plan = json.loads(plan_file.read_text()) if plan_file.exists() else {}
    if not all(isinstance(s.get("toon"), dict) for s in plan.get("shots") or []) or len(plan.get("shots") or []) != len(shots):
        apply_to_plan(plan_file, None)
        plan = json.loads(plan_file.read_text())
        log("[toon] plano sem desenho do LLM: usando o palpite automático")
    by = {s["index"]: s for s in plan["shots"]}
    cenas = {"hook": plan["toon"]["hook"], "chars": plan["toon"]["chars"], "shots": []}
    for s in shots:
        t = dict(by[s["index"]]["toon"])
        t.pop("line", None)
        t["text"] = s.get("text") or by[s["index"]].get("words") or ""
        cenas["shots"].append(t)
        s["toon"], s["anim"], s["scene"] = by[s["index"]]["toon"], by[s["index"]]["anim"], by[s["index"]]["scene"]
    day, slot = _day_slot(plan_file)
    cenas["scenes"] = _video_bgs({t["scene"] for t in cenas["shots"]}, day, slot, out_mp4.parent / f".bg-slot-{slot}")
    cj = out_mp4.with_suffix(".cenas.json")
    cj.write_text(json.dumps(cenas, ensure_ascii=False, indent=1))
    music = pick_music(key)
    cmd = [sys.executable, str(TOON / "toon.py"), "--scenes", str(cj), "--audio", str(voice), "--alignment", str(alignment), "--out", str(out_mp4)]
    if music:
        cmd += ["--music", str(music)]
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=TOON)
    if r.returncode != 0 or not out_mp4.exists():
        raise RuntimeError("toon.py falhou: " + (r.stderr or r.stdout)[-800:])
    # volume no padrão do canal (-14 LUFS): só o áudio é recodificado
    loud = out_mp4.with_suffix(".loud.mp4")
    m = subprocess.run(["ffmpeg", "-nostats", "-i", str(out_mp4), "-vn", "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", m.stderr)
    gain = max(-12.0, min(20.0, -13.5 - float(found[-1]))) if found else 8.0
    n = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out_mp4), "-c:v", "copy",
                        "-af", f"volume={gain:.2f}dB,alimiter=limit=0.84:level=false",
                        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(loud)], capture_output=True, text=True)
    if n.returncode == 0 and loud.exists():
        loud.replace(out_mp4)
    else:
        loud.unlink(missing_ok=True)
        log("[toon] loudnorm falhou: " + n.stderr[-200:])
    import shutil
    shutil.rmtree(out_mp4.parent / f".bg-slot-{slot}", ignore_errors=True)
    log(f"[toon] {out_mp4.name} em {time.time() - t0:.0f}s")
    return {"music": music.name if music else None, "engine": "toon", "sfx": "toon"}
