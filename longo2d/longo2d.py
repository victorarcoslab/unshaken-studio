"""Vídeo longo diário no estilo 2D raio-x ("Inside Out"), horizontal 16:9, 8+ min. Grátis, sem Claude.

    python longo2d/longo2d.py [--teste] [--publicar] [--data AAAA-MM-DD]

Roteiro: o mesmo roteirista do longo do canal (longo/longo.py step_roteiro: Gemini, capítulos, retenção, checagem
de contas e tema nunca repetido) -> diretor de cenas (Gemini escolhe, para cada corte, uma cena do cardápio fixo de
src/scenes.js; nenhum código é escrito pelo modelo) -> voz Kokoro (voz do canal) -> tempos das palavras (Whisper)
-> desenho quadro a quadro no Chrome headless + trilha procedural -> SEO + capa -> QA -> YouTube PÚBLICO.
Histórico (temas já feitos) em longo2d/historico.json; resultado de cada rodada em longo2d/saida/<data>.json.
"""
from __future__ import annotations
import argparse, json, os, re, shutil, subprocess, sys, time, types
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LONGO = ROOT / "longo"
sys.path.insert(0, str(LONGO)); sys.path.append(str(ROOT))
sys.modules["visual"] = types.SimpleNamespace(NAME="inside2d", DRAWS_LABELS=True)   # o motor de imagens paradas não é usado aqui
import longo as L                      # noqa: E402  (roteirista, YouTube, histórico do canal)
from llm import ask_json               # noqa: E402

PY = sys.executable
HIST = HERE / "historico.json"
OUT = HERE / "saida"
CANAL = L.CANAL
SCENES = {
    "talk": "the cartoon host in a room reacting. mood neutral|happy|shock|smirk|think|sad|worried. Optional label (max 16 chars) pops on a yellow card on 'on', or prop held + prop2 floating beside him.",
    "two": "two people talking (the story's characters). who left|right = who speaks; label = what they say (max 40 chars, in a speech bubble). mood.",
    "prop": "one object huge in a spotlight (prop) with a pointer label. crack=true squashes it on 'on'.",
    "number": "one huge figure (big, max 8 chars, e.g. '$4,200', '73%', '1,200 KM') pops on 'on'; label = what it is (max 24 chars); optional prop beside.",
    "versus": "two sides compared: prop + label (left, the wrong / old / losing side) vs prop2 + label2 (right, the better side); red X left, check right on 'on'.",
    "chart": "bar chart; values = 2-6 numbers in order; effect 'down' = last bar crashes red, else it grows green; label = title (max 24 chars).",
    "money": "stack of coins growing (effect up) or melting away (effect down); label = amount (e.g. '+$1,500', '-$900').",
    "timer": "stopwatch, time passing; labels = 2-4 short time steps (e.g. ['MONTH 1','MONTH 6','YEAR 2']); optional prop.",
    "calendar": "a date card drops in: big = year or day (max 5 chars), small = month or word (max 10 chars); optional label.",
    "myth": "ONLY for a popular belief that is FALSE: the date/number card (big, small) gets a red X on 'on'.",
    "danger": "warning: prop in a pulsing red ring, warning sign, red label (e.g. 'SCAM!', 'TOO LATE').",
    "travel": "prop flies along a dotted path toward prop2 (e.g. plane to globe, cash to bank building); label = destination or what moves.",
    "list": "up to 3 short items (max 20 chars each) appear one by one; mark 'check' (good steps) or 'x' (mistakes).",
    "map": "spinning globe; pins drop; label = place, optional label2 = second place (a route between them).",
    "quote": "a short sentence of wisdom on a paper card: label = the words (max 60 chars), small = who said it (only a real, correctly attributed quote) or ''.",
    "xray_heart": "x-ray body with a beating heart (stress, fear, effort, excitement); effect fast|slow; label.",
    "xray_brain": "x-ray head with a glowing brain (thinking, habits, emotions, decisions); effect 'alarm' (stress, panic) or 'calm'; label = brain part or idea.",
    "xray_swallow": "x-ray body, the prop goes from the mouth down to the stomach (eating, swallowing, pills).",
    "stomach": "inside the stomach, the prop floats in acid (digestion). crack=true = red X.",
}
BODY = (r"\b(body|heart|brain|mind|stomach|blood|breath|lungs?|feel|fear|stress|anxi|panic|nerv|muscle|skin|eat|ate|"
        r"swallow|sleep|hungry|pulse|sweat|calm|emotion|habit|memor|thought|dopamine|cortisol|adrenaline)")
PROPS = ["coin", "cash", "moneybag", "card", "house", "car", "factory", "building", "doc", "key", "lock", "gear", "rocket",
         "planet", "ringed", "globe", "magnifier", "crown", "ship", "plane", "train", "bridge", "flag", "clock", "shield", "chart",
         "idea", "heartshape", "scroll", "mask", "envelope", "laptop", "tree", "mountain", "phone", "bulb", "battery",
         "magnet", "ice", "drop", "tablet", "coffee", "apple", "egg", "candy", "brain", "lungs", "bacteria", "sun", "bone", "seed"]
ENGINE = ["index.html", "fonts", "src", "tools", "voz.py", "palavras.py"]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def jload(p: Path, d=None):
    return json.loads(p.read_text()) if p.exists() else d


def run(cmd, cwd, timeout=None):
    log("$", " ".join(map(str, cmd))[:200])
    r = subprocess.run(list(map(str, cmd)), cwd=cwd, text=True, capture_output=True, timeout=timeout)
    print((r.stdout or "")[-1200:], (r.stderr or "")[-1200:], flush=True)
    if r.returncode:
        raise RuntimeError(f"falhou: {cmd[0]} {cmd[1] if len(cmd) > 1 else ''}: {(r.stderr or r.stdout)[-400:]}")
    return r.stdout


# ---------------------------------------------------------------- histórico (temas nunca repetidos)
_orig_history = L.history


def history() -> list[dict]:
    seen, out = set(), []
    for h in (_orig_history() or []) + (jload(HIST, []) or []):
        k = (h.get("title") or "").lower()
        if k and k not in seen:
            seen.add(k); out.append(h)
    return out


L.history = history

# Semente (Short vencedor): o mesmo Short virava o longo de vários dias seguidos (4% rule 3x, Brasil mais alto 3x),
# porque o histórico do longo2d não guardava origem_short. Agora guarda, e a semente é recusada se já foi usada
# ou se parece com um longo dos últimos 7 dias.
_orig_seed = L.short_vencedor


def short_vencedor(hist):
    s = _orig_seed(hist)
    if not s:
        return s
    h = history()
    recentes = [x.get("title") or "" for x in h[-7:]] + [x.get("topic") or "" for x in h[-7:]]
    t = L._tokens(s["title"])
    parecido = any(t and L._tokens(o) and len(t & L._tokens(o)) / len(t | L._tokens(o)) >= 0.25 for o in recentes)
    if s["id"] in {x.get("origem_short") for x in h} or parecido:
        print(f"semente recusada (já virou longo): {s['title']}", flush=True)
        return None
    return s


L.short_vencedor = short_vencedor
L.WORDS_MAX = int(L.WORDS_MAX * 1.08)     # o roteirista passa um pouco da faixa às vezes (Cold Front: 1.872 > 1.870)


# ---------------------------------------------------------------- roteiro -> cortes
def split_beat(say: str) -> list[str]:
    """Um beat (16-26 palavras, ~7 s) vira 2 cortes de ~3,5 s, cortando numa pausa natural perto do meio."""
    ws = say.split()
    if len(ws) < 12:
        return [say]
    mid, best = len(ws) / 2, None
    for k in range(4, len(ws) - 4):
        w = ws[k - 1]
        score = abs(k - mid) - (3 if re.search(r"[.?!]$", w) else 2 if w.endswith((",", ";", ":")) else 0)
        if best is None or score < best[0]:
            best = (score, k)
    k = best[1]
    return [" ".join(ws[:k]), " ".join(ws[k:])]


def to_lines(script: dict) -> list[dict]:
    lines = []
    for ci, c in enumerate(script["chapters"]):
        for bi, b in enumerate(c["beats"]):
            parts = split_beat(b["say"])
            for k, t in enumerate(parts):
                ln = {"text": t, "chapter": ci, "beat_label": b.get("label", ""), "beat_scene": b.get("scene", "")}
                if ci > 0 and bi == 0 and k == 0:
                    ln["chapter_title"] = c["title"]
                if k == len(parts) - 1 and bi == len(c["beats"]) - 1:
                    ln["gap"] = 0.75
                lines.append(ln)
    return lines


DIRECTOR = """You are the art director of a flat 2D cartoon explainer channel (simple cartoon host, x-ray views, bold
captions, 16:9). For EVERY narration line below pick one scene from this fixed menu and fill its fields so the picture
shows exactly what that line says (concrete, literal, easy to read in 3 seconds):
""" + "\n".join(f"- {k}: {v}" for k, v in SCENES.items()) + """
Props (use the closest; never invent names): """ + ", ".join(PROPS) + """.
Every scene has "on": ONE word copied from its line (the key moment lands on it).
Rules: never the same type on two lines in a row; use at least 9 different types per chapter; prefer number / chart /
money / versus / list / map / timer / calendar when the line has a figure, a comparison, steps, a place or a time;
"two" when characters talk; xray_* only when the line is about the body or the mind. Labels are short UPPERCASE and
must restate a word or figure from THAT line (figures copied exactly, never an idea the line does not say). Pick a
prop that is literally what the line talks about. No real logos, no brand art.
Answer ONLY JSON: {"scenes": [{"i": <line index>, "type": "...", ...fields}]} with one entry per line, in order."""


def fallback_scene(ln: dict, i: int) -> dict:
    lab = str(ln.get("beat_label") or "").upper()[:16]
    cyc = ["talk", "prop", "talk", "number" if re.search(r"\d", lab) else "prop"]
    t = cyc[i % len(cyc)]
    sc = {"type": t, "prop": PROPS[i % 12], "mood": ["neutral", "think", "shock", "smirk"][i % 4]}
    if lab:
        sc["label"] = lab
        if t == "number":
            sc["big"] = re.findall(r"[$€£]?[\d.,]+%?", lab)[0][:8]
    return sc


def clean_scene(sc: dict, ln: dict) -> dict:
    sc = {k: v for k, v in sc.items() if k != "i"}
    if sc.get("type") not in SCENES:
        sc["type"] = "talk"
    for k in ("prop", "prop2"):
        if k in sc and sc[k] not in PROPS:
            sc[k] = "shape" if k == "prop" else "globe"
    words = [re.sub(r"[^a-z0-9']", "", w.lower()) for w in ln["text"].split()]
    if re.sub(r"[^a-z0-9']", "", str(sc.get("on", "")).lower()) not in words:
        sc["on"] = max(ln["text"].split(), key=lambda w: len(re.sub(r"[^a-zA-Z]", "", w)))
    for k in ("label", "label2", "big", "small"):
        v = sc.get(k)
        if isinstance(v, dict):                       # o modelo às vezes manda {"text": ...}: vira "[object Object]" na tela
            v = next((x for x in v.values() if isinstance(x, (str, int, float))), "")
        if isinstance(v, list):
            v = " ".join(map(str, v))
        if v is not None:
            sc[k] = str(v)[:60]
    for k in ("labels", "items"):
        if isinstance(sc.get(k), list):
            sc[k] = [str(x.get("text", next(iter(x.values()), "")) if isinstance(x, dict) else x)[:24] for x in sc[k]][:4]
    for k in ("figure", "value", "number", "amount"):        # o modelo às vezes troca o nome do campo
        if sc.get(k) and not sc.get("big"):
            sc["big"] = str(sc[k])[:10]
    if sc["type"] in ("calendar", "myth") and not re.search(r"\d", str(sc.get("big", ""))):
        sc.pop("big", None)
    if sc["type"] == "money" and not re.search(r"[$€£\d]", str(sc.get("label", ""))):
        sc = {**sc, "type": "prop", "prop": sc.get("prop") or "idea"}
    if sc["type"] in ("number", "calendar", "myth") and not sc.get("big"):
        nums = re.findall(r"[$€£]?\d[\d.,]*%?", ln["text"])
        if nums:
            sc["big"] = nums[0].rstrip(".,")[:10]
        else:
            sc["type"] = "talk"
    low = ln["text"].lower()
    if sc["type"].startswith("xray") or sc["type"] == "stomach":
        if not re.search(BODY, low):
            sc = {**sc, "type": "prop", "prop": sc.get("prop") or "idea"}
    if sc["type"] in ("prop", "danger", "travel", "xray_swallow", "stomach") and not sc.get("prop"):
        sc["prop"] = "doc"
    return sc


def direct(lines: list[dict], script: dict):
    chs = sorted({l["chapter"] for l in lines})
    for ci in chs:
        idx = [i for i, l in enumerate(lines) if l["chapter"] == ci]
        txt = "\n".join(f"{i}. {lines[i]['text']}" for i in idx)
        got = {}
        for attempt in range(3):
            try:
                d = ask_json(DIRECTOR, f"Video: {script['title']}\nSubjects: {json.dumps(script.get('characters', []))[:600]}\n"
                                       f"Chapter: {script['chapters'][ci]['title']}\nLines:\n{txt}", temperature=0.6)
                got = {int(s.get("i", -1)): s for s in (d.get("scenes") or []) if isinstance(s, dict)}
                if sum(1 for i in idx if i in got) >= len(idx) * 0.8:
                    break
            except Exception as e:
                log("diretor:", type(e).__name__, str(e)[:200])
        for i in idx:
            lines[i]["scene"] = clean_scene(got[i], lines[i]) if i in got else fallback_scene(lines[i], i)
    count = {}
    for ln in lines:                                  # no máximo 2 de cada cena forte por capítulo (menos repetição)
        t = ln["scene"]["type"]; k = (ln["chapter"], t)
        count[k] = count.get(k, 0) + 1
        if t not in ("talk", "prop", "two", "number") and count[k] > 2:
            ln["scene"] = {**ln["scene"], "type": "talk", "mood": ln["scene"].get("mood") or "think"}
    prev = None
    for i, ln in enumerate(lines):                    # nada de dois cortes seguidos com a mesma cena
        if ln.get("chapter_title"):
            ln["scene"] = {"type": "chapter", "label": ln["chapter_title"], "small": f"PART {ln['chapter']}", "on": ln["text"].split()[0]}
        elif i == 0:
            ln["scene"] = {**ln["scene"], "type": "hook" if ln["scene"]["type"] in ("talk", "hook") else ln["scene"]["type"]}
        if ln["scene"]["type"] == prev:
            alt = "prop" if prev != "prop" else "talk"
            ln["scene"] = {**ln["scene"], "type": alt, "prop": ln["scene"].get("prop") or "idea"}
        prev = ln["scene"]["type"]
    last = lines[-1]["scene"]
    lines[-1]["scene"] = {"type": "outro", "on": last.get("on", ""), "label": "SUBSCRIBE"}


# ---------------------------------------------------------------- SEO e capa
def seo(script: dict, lines: list[dict], timing: dict) -> dict:
    s = ask_json(L.STYLE, f"""Write the YouTube metadata for this long-form video (flat 2D cartoon explainer).
Working title: {script['title']}\nPremise: {script.get('premise')}\nChapters: {[c['title'] for c in script['chapters']]}
Answer JSON: {{"title": "max 65 characters, curiosity + clear benefit, truthful, no ALL CAPS words",
"description": "2 short paragraphs: the first sentence repeats the promise with the main keyword, then what the viewer
learns. No hashtags, no links, no timestamps.", "tags": ["12 to 18 search phrases, lower case"], "hashtags": ["3, without #"],
"thumb_text": "2 to 4 words, punchy number or tension, different words from the title",
"thumb_prop": "one of: {', '.join(PROPS)}"}}""", temperature=0.7)
    title = str(s.get("title") or script["title"]).strip()[:95]
    if L.too_similar(title, [h["title"] for h in history()]):
        title = script["title"][:95]
    starts = [ln["start"] for ln in timing["lines"]]
    chaps = [(0, script["chapters"][0]["title"] or "Intro")]
    for i, ln in enumerate(lines):
        if ln.get("chapter_title"):
            chaps.append((int(starts[i]), ln["chapter_title"]))
    stamp = lambda x: f"{x // 60}:{x % 60:02d}"
    aviso = " ".join(x for x in re.split(r"(?<=\.)\s+", CANAL.get("aviso", "")) if "photo" not in x.lower())
    desc = (str(s.get("description") or script.get("premise", "")).strip() + "\n\nChapters\n"
            + "\n".join(f"{stamp(t)} {n}" for t, n in chaps) + "\n\n" + CANAL.get("chamada", "") + "\n\n" + aviso + "\n\n"
            + " ".join("#" + re.sub(r"\W", "", h) for h in (s.get("hashtags") or [])[:3]))
    tags, n = [], 0
    for t in s.get("tags") or []:
        t = str(t).strip().lower()
        if t and n + len(t) + 1 <= 450:
            tags.append(t); n += len(t) + 1
    tt = " ".join(str(s.get("thumb_text") or "").split()[:4])[:26] or title.split(":")[0][:26]
    tp = s.get("thumb_prop") if s.get("thumb_prop") in PROPS else "idea"
    return {"title": title, "description": desc[:4900], "tags": tags, "thumb_text": tt, "thumb_prop": tp, "chapters": chaps}


def yt_upload_public(video: Path, title: str, description: str, tags: list[str]) -> str:
    import requests
    body = {"snippet": {"title": title[:100], "description": description[:5000], "tags": tags, "categoryId": "27",
                        "defaultLanguage": "en-US", "defaultAudioLanguage": "en-US"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False, "embeddable": True}}
    size = video.stat().st_size
    r = requests.post("https://www.googleapis.com/upload/youtube/v3/videos", timeout=60,
                      params={"uploadType": "resumable", "part": "snippet,status"}, data=json.dumps(body),
                      headers={**L.yt_headers(), "Content-Type": "application/json; charset=UTF-8",
                               "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    if r.status_code != 200:
        raise RuntimeError(f"início do upload: HTTP {r.status_code} {r.text[:300]}")
    session, offset, tries, chunk = r.headers["Location"], 0, 0, 16 * 1024 * 1024
    with video.open("rb") as f:
        while True:
            f.seek(offset); data = f.read(chunk)
            try:
                r = requests.put(session, data=data, timeout=600, headers={
                    **L.yt_headers(), "Content-Range": f"bytes {offset}-{offset + len(data) - 1}/{size}"})
            except requests.RequestException:
                r = None
            if r is not None and r.status_code in (200, 201):
                return r.json()["id"]
            if r is not None and r.status_code == 308:
                rng = r.headers.get("Range"); offset = int(rng.split("-")[1]) + 1 if rng else 0; tries = 0
                continue
            tries += 1
            if tries > 5 or (r is not None and r.status_code < 500 and r.status_code != 429):
                raise RuntimeError(f"upload: HTTP {getattr(r, 'status_code', 'rede')} {getattr(r, 'text', '')[:300]}")
            time.sleep(2 ** tries)


QA = """You review a long 16:9 flat 2D cartoon explainer before it goes public. The image is a contact sheet (one frame
every ~20 s, time-stamped). Flag only REAL defects a viewer would notice: empty or broken frames, garbled or misspelled
on-screen text, labels that cover each other, a picture that obviously contradicts its narration. Narration excerpt:
{text}
Answer ONLY JSON: {{"ok": true|false, "problems": ["time: problem"]}}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teste", action="store_true", help="2 capítulos (~4 min), nunca publica")
    ap.add_argument("--publicar", action="store_true")
    ap.add_argument("--data", default="")
    a = ap.parse_args()
    day = a.data or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    hist = jload(HIST, [])
    if a.publicar and any(h.get("date") == day and h.get("video_id") for h in hist):
        log(f"{day}: longo 2D já publicado ({[h['video_id'] for h in hist if h.get('date') == day]}); nada a fazer"); return 0
    W = HERE / "work" / day
    if W.exists() and not (W / "roteiro.json").exists():
        shutil.rmtree(W)
    W.mkdir(parents=True, exist_ok=True)
    res = {"date": day, "canal": CANAL.get("nome"), "status": "começou", "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    OUT.mkdir(exist_ok=True)
    step = "roteiro"
    t0 = time.time()
    try:
        script = L.step_roteiro(day, W, a.teste)
        log(f"roteiro: {script['title']!r} ({script['words']} palavras)")
        step = "diretor"
        lines = to_lines(script)
        direct(lines, script)
        P = W / "proj"
        shutil.rmtree(P, ignore_errors=True); P.mkdir()
        for f in ENGINE:
            (shutil.copytree if (HERE / f).is_dir() else shutil.copy)(HERE / f, P / f)
        speed = float(CANAL.get("velocidade", 1.0))
        ident = jload(ROOT / "motor2d" / "canal.json", {}) or {}     # mesma identidade dos Shorts 2D do canal (cores, apresentador, voz)
        js = {"title": script["title"], "voice": ident.get("voz") or CANAL.get("voz", "am_michael"), "speed": speed,
              "visual": {k: v for k, v in (ident.get("visual") or {}).items() if k in ("palette", "host", "acentos")}, "lead": 0.5, "outro": 1.2,
              "gap": 0.32, "music": "bed", "lines": [{"text": l["text"], "chapter": l["chapter"], "scene": l["scene"],
                                                       **({"gap": l["gap"]} if "gap" in l else {})} for l in lines]}
        (P / "script.json").write_text(json.dumps(js, indent=1, ensure_ascii=False))
        step = "voz"
        for _ in range(2):
            run([PY, "voz.py", "."], P, timeout=3600)
            dur = jload(P / "data/lines.json")["duration"]
            if a.teste or 490 <= dur <= 850:
                break
            if dur > 850:                                                   # canal sem verificação não sobe acima de 15 min
                js["speed"] = round(min(1.3, js["speed"] * dur / 800), 3)
            elif js["speed"] <= 0.86:
                break
            else:                                                           # curto demais para monetizar: fala mais devagar
                js["speed"] = round(max(0.86, js["speed"] * dur / 500), 3)
            (P / "script.json").write_text(json.dumps(js, indent=1, ensure_ascii=False))
            log(f"duração {dur:.0f}s fora de 8:10-14:10 -> velocidade {js['speed']}")
        log(f"voz: {dur:.0f}s")
        step = "palavras"
        run([PY, "palavras.py", "."], P, timeout=3600)
        step = "render"
        run(["node", "tools/capture.mjs", "check"], P, timeout=1800)
        run(["node", "tools/capture.mjs", "cues"], P, timeout=600)
        run([PY, "tools/mix.py", "."], P, timeout=1800)
        run(["node", "tools/capture.mjs", "sheet", "review/all.jpg", str(max(8.0, round(dur / 40, 1))), "6"], P, timeout=1800)
        try:
            qa = ask_json("You review cartoon video frames.", QA.format(text=" ".join(l["text"] for l in lines)[:3000]),
                          images=[str(P / "review/all.jpg")], temperature=0.1)
        except Exception as e:
            qa = {"ok": None, "problems": [f"QA indisponível: {e}"[:200]]}
        log("QA visual:", json.dumps(qa, ensure_ascii=False)[:600])
        t = time.time()
        run(["node", "tools/capture.mjs", "video", "renders/video.mp4"], P, timeout=6 * 3600)
        log(f"render: {time.time() - t:.0f}s")
        video = P / "renders/video.mp4"
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                                   capture_output=True, text=True).stdout or 0)
        step = "seo"
        meta = seo(script, lines, jload(P / "data/lines.json"))
        (P / "data/thumb.json").write_text(json.dumps({"text": meta["thumb_text"], "prop": meta["thumb_prop"]}))
        run(["node", "tools/capture.mjs", "thumb", "renders/thumb_full.jpg"], P, timeout=600)
        run(["ffmpeg", "-v", "error", "-y", "-i", "renders/thumb_full.jpg", "-vf", "scale=1280:720", "-q:v", "3", "renders/thumb.jpg"], P)
        res.update(status="pronto", title=meta["title"], topic=script.get("topic"), duration=round(dur, 1), qa_visual=qa,
                   words=script["words"], minutos_de_maquina=round((time.time() - t0) / 60, 1))
        problems = []
        if not a.teste and dur < 480:
            problems.append(f"duração {dur:.0f}s abaixo de 8 min")
        if dur > 14.5 * 60:
            problems.append(f"duração {dur:.0f}s acima de 14:30 (canal sem verificação)")
        if problems:
            res.update(status="reprovado", problems=problems)
        elif a.publicar and not a.teste:
            step = "publicar"
            pl = L.yt_playlist()
            desc = meta["description"] + (f"\n\nAll full episodes: https://www.youtube.com/playlist?list={pl}" if pl else "")
            vid = yt_upload_public(video, meta["title"], desc, meta["tags"])
            res.update(status="publicado", video_id=vid, url=f"https://youtu.be/{vid}")
            log("PUBLICADO:", res["url"])
            try:
                L.yt_thumbnail(vid, P / "renders/thumb.jpg"); res["capa"] = "ok"
            except Exception as e:
                res["capa"] = f"sem capa personalizada: {str(e)[:160]}"
            if pl:
                try:
                    L.yt_playlist_add(pl, vid)
                except Exception as e:
                    log("playlist:", e)
            hist.append({"date": day, "title": meta["title"], "topic": script.get("topic"), "video_id": vid,
                         "duration": round(dur, 1), "motor": "inside2d",
                         **({"origem_short": script["origem_short"]["id"]} if script.get("origem_short") else {})})
            HIST.write_text(json.dumps(hist, indent=1, ensure_ascii=False))
        else:
            res["status"] = "pronto, sem publicar (teste)"
        res["etapa"] = "fim"
    except Exception as e:
        res.update(status="erro", etapa=step, erro=f"{type(e).__name__}: {e}"[:1500])
        log("ERRO", step, e)
    res["minutos_de_maquina"] = round((time.time() - t0) / 60, 1)
    (OUT / f"{day}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    log(json.dumps(res, ensure_ascii=False)[:1500])
    return 0 if res["status"].startswith(("publicado", "pronto")) else 1


if __name__ == "__main__":
    sys.exit(main())
