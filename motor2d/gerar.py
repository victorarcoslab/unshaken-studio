"""Roteirista + diretor de cenas automático do motor 2D (Gemini grátis, nunca Claude).

    python motor2d/gerar.py [--tema "texto"]      -> motor2d/script.json

1. Gemini escolhe um tema novo (nicho do canal, fora de motor2d/feitos.json) e escreve ~19 s de narração em linhas
   (uma linha = um corte), legendas e, para cada linha, uma cena do cardápio fixo (src/shots.js) com um objeto da
   biblioteca (src/core/kit.js PROPS). Nenhum código é escrito pelo modelo: só escolhas validadas aqui.
2. Um segundo pedido ao Gemini checa os fatos. Reprovou: refaz com o motivo (até 4 vezes).
"""
from __future__ import annotations
import argparse, json, random, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from llm import ask_json  # noqa: E402

CANAL = json.loads((HERE / "canal.json").read_text())

SCENES = {
    "hook": "Room, the cartoon host holds the prop. action 'eat' = puts it in his mouth and gulps (only for swallowing topics); action 'show' = holds it up, shocked on 'on'.",
    "react": "Room, the host reacts. mood 'shock'|'smirk'|'think'. Optional label = 1-2 word exclamation popping on 'on' (e.g. 'WAIT!'). Optional prop held.",
    "think": "Room, the host thinking, a thought cloud with the prop and/or a short label (e.g. 'WHY?'). mood 'smirk' optional.",
    "xray_swallow": "X-ray body, the prop travels from mouth down to the stomach (only body/food topics).",
    "xray_heart": "X-ray body with a big beating heart. effect 'fast'|'slow'|'normal'. label = short pill (e.g. '150 BPM'). Only body topics.",
    "stomach": "Inside the stomach, the prop floats in acid. effect 'acid'|'dissolve'|'none'. crack=true -> red X on 'on'; else label = tag. Only body/food topics.",
    "gut": "X-ray intestine, the prop travels through it. Only body/food topics.",
    "timer": "Stopwatch spinning, labels = 2-3 short time steps (e.g. ['DAY 1','DAY 30']). exit=true -> the prop zips away on 'on'.",
    "myth": "ONLY for a popular belief that is FALSE (red X = not true). Tear-off card with big (<=4 chars) and small (<=8 chars).",
    "danger": "The prop in a pulsing red ring with a warning sign; label = red pill (e.g. 'TOXIC', 'SCAM'). crack=true shows it broken.",
    "number": "One huge value (big, <=8 chars, e.g. '$4,000', '37°C', '3X') pops on 'on', label = pill under it; optional prop above.",
    "versus": "Two props side by side: prop (left, the wrong/worse one) and prop2 (right, the better one), label/label2 under them; on 'on' red X left, check right.",
    "crunch": "Teeth bite three copies of the prop and crack/squash them; label = sound word. Only eating topics.",
    "travel": "The prop flies across the screen along an arrow; label = pill (e.g. 'TO YOUR LIVER', 'OFFSHORE').",
    "chart": "Bar chart: values = 3-5 numbers (relative heights); effect 'down' = the last bar is red with a falling arrow, 'up' = last bar yellow; big = value (<=8 chars) on 'on'; label = pill (e.g. '2008').",
    "stack": "Copies of the prop (coin, bill...) pile up; big = amount (<=8 chars) on 'on', label = pill.",
    "map": "Old paper map: a red pin at where ('north'|'south'|'east'|'west'|'center'|'island'), optional route to 'to' (same choices); big = gold ribbon text (a year or place, <=10 chars); label = red pill; optional prop near the pin.",
    "phone": "A phone screen; labels = 2-3 short chat messages (<=18 chars each); the last turns red with a warning on 'on'; label = red pill above (e.g. 'SCAM').",
    "building": "A tower (a company or a structure) rises floor by floor; label = its name on top (<=12 chars); effect 'fall' = it cracks and tips over on 'on', otherwise an up arrow.",
    "clue": "Dark room, spotlight on the prop (the clue) and a magnifier slides in; label = tag (<=14 chars) on 'on'.",
    "outro": "Optional, LAST line only. The host wags his finger at the camera, grins on 'on'. exit=true -> the prop flies away.",
}
PROPS = ["gum", "pit", "cherry", "coin", "ice", "drop", "tablet", "battery", "magnet", "bulb", "phone", "seed", "bean", "bone",
         "apple", "egg", "coffee", "candy", "bubble", "brain", "lungs", "bacteria", "sun", "bill", "moneybag", "card", "house",
         "car", "rocket", "globe", "gear", "lock", "key", "letter", "crown", "flag", "bridge", "plane", "ship", "magnifier",
         "footprint", "clock", "question", "mask", "trophy", "heartprop", "shield", "mountain", "island"]
BANNED = CANAL.get("evitar", [])
FICCAO = bool(CANAL.get("ficcao"))
# Padrão vencedor (14/12): medido nos Shorts 2D mais vistos dos 10 canais. Canal sem "padrao" no canal.json fica como era.
PADRAO = CANAL.get("padrao") or {}
TITULO_MAX = int(PADRAO.get("titulo_max", 48))
# Duração alvo do canal (canal.json "alvo_s", padrão 69 s). Medição de 15/12: a curva de retenção cai até o fim em quase
# todos os canais, então vídeo mais curto sobe a % média assistida. A voz sai a ~2,55 palavras por segundo.
ALVO = float(CANAL.get("alvo_s", 69))
W_MIN, W_MAX = int(ALVO * 2.5), int(ALVO * 2.8)
L_MIN, L_MAX = max(12, int(ALVO / 2.9)), int(ALVO / 2.15)
PADRAO_TXT = "" if not PADRAO else f"""
WINNING PATTERN (measured on our most-viewed Shorts; follow it strictly)
- The viewer is the main character: line 1 says "you" or "your" and is about something they did, own, use or could do today.
- ONE concrete everyday thing in plain words. No jargon, no technical name and no person the viewer must already know
  in the title or in the first two lines (names come later, inside the story).
- Line 1 is 6-10 words and states the action and what is at stake, as a question or a flat shocking fact. The first
  scene shows the thing itself in action, never the host just talking. {PADRAO.get('gancho', '')}
- Then the consequences in order of time, step by step (use "timer" and "number"): every step has a number or a visible change.
- Title: at most {TITULO_MAX} characters, one simple idea, no colon, no parentheses, no channel name, no subtitle.
  Same STRUCTURE as these examples but about your new topic (never reuse their topics): {" / ".join(PADRAO.get('titulos', []))}
- Stay inside this channel's niche. Never make a video about: {PADRAO.get('fora', 'topics of other niches')}.
"""

SYSTEM = f"""You write and direct {ALVO - 4:.0f}-to-{ALVO + 4:.0f}-second faceless YouTube Shorts for the channel "{CANAL['nome']}" ({CANAL['nicho']}).
Look: flat 2D cartoon (one friendly cartoon host in a room, flat props, paper maps, charts, bold captions). No stick figures.
What a video is about: {CANAL['formato']}
{PADRAO_TXT}Good scene types for this channel: {", ".join(CANAL.get('cenas', []))}. Good props: {", ".join(CANAL.get('props', []))}.

NARRATION RULES
- {W_MIN} to {W_MAX} words in total (HARD LIMIT: count them), {L_MIN} to {L_MAX} lines of 4-10 words. A line is a CUT (1.5-3 s), not a sentence: split sentences at natural pauses.
- Talk like telling a friend: flowing sentences with connecting words ("Well,", "so", "but", "which means").
  Plain spoken words a 12-year-old follows (never textbook or medical-report wording) and "you" whenever the story allows.
- THE FIRST 10 SECONDS decide everything (our retention curves: most viewers who leave do it between second 4 and
  second 12, right after the hook, while the video is still "getting started"):
  * Line 1 (at most 9 words) is a cold open: the single most surprising concrete fact or moment of the whole story,
    already happening. Never a greeting, a setting, a date or a warm-up ("Imagine", "Did you know", "Have you ever",
    "Picture this", "Let me tell you", "What if I told you", "In nineteen...").
  * Lines 2 and 3 never explain, promise or announce ("here is what happens", "let's find out", "you won't believe",
    "here's the thing"): each adds one NEW concrete detail that raises the stakes (a number, a danger, who is affected).
  * By line 4 at the latest, plant ONE specific open question that only the last three lines answer (for example
    "But one of the three had already lied." or "The real damage only shows up on day thirty."). Never answer it early.
- ONE story with a spine, not a list: setup -> it gets worse step by step -> a turn ("But ...") near the middle -> the
  answer to the open question in the last three lines. Every line adds a new fact AND a new picture: never restate,
  never summarize, no filler, no "in this video". Keep the best detail for the end and tease it with a SPECIFIC hint,
  never with a stock phrase ("but that's not the strangest part", "but it gets worse", "and that's not all").
- THE END: the last line is the final reveal itself, short, a complete sentence (never an unfinished one ending in
  "..."), written so that line 1 sounds like its natural next sentence when the Short loops. No moral, no advice paragraph, no "so next time", no
  "remember", no "follow for more", no goodbye.
- Numbers written as said ("seven", "four thousand dollars"). Original writing, never copied from other creators.
""" + ("""- FICTION: an original fair-play mini mystery (invented small-town people, no real crimes, no violence on screen);
  every clue needed is shown; the last line asks the viewer to solve it. "sources": ["original fiction"].
""" if FICCAO else """- Every fact must be true and mainstream; cite 2 real reputable sources (encyclopedias, official sites, major
  newspapers, universities). No made-up numbers, no defamation, no medical/financial advice beyond common sense.
""") + f"""
CAPTIONS ("caps"): chunks separated by " | ", 1-3 words each, UPPERCASE, exactly ONE word per chunk marked with *
(the key word, goes yellow). Each chunk starts with the same word that is spoken at that moment. Example:
"text": "Well, it slides right down into your stomach," -> "caps": "WELL, IT *SLIDES | INTO YOUR *STOMACH"

SCENES: every line has "scene": {{"type": ..., "prop": ..., "on": "<one word copied from that line's text>", ...}}.
Types (fields in the description):
""" + "\n".join(f"- {k}: {v}" for k, v in SCENES.items()) + f"""
Props (pick the closest, or {{"name":"shape","shape":"circle|oval|square|blob","color":"#RRGGBB"}}): {", ".join(PROPS)}.
Line 1's scene uses a prop from the list that the viewer recognizes at once (never a custom shape). The first four lines each show a thing or an event, in four different types, and are never "react", "think" or "outro" (the host just standing there loses the viewer).
The last line shows the final reveal itself (use "outro" only if the story truly ends on the host). Use at least {min(9, max(6, L_MIN // 2))} different types, change the picture on every line, and never the same type on two lines in a row.
Labels are short UPPERCASE (max 14 chars). Never show real logos; a company name as plain text is fine.

Also write YouTube metadata: "title" (max {TITULO_MAX if PADRAO else 70} chars, curiosity-driven but honest, no ALL CAPS), "description" (2 short
sentences), "tags" (8-12 search phrases).
Answer ONLY JSON: {{"title": "...", "topic": "short topic name", "description": "...", "tags": ["..."],
"sources": ["...", "..."], "lines": [{{"text": "...", "caps": "...", "scene": {{...}}}}]}}"""

CHECK = ("""You check the logic of a short fictional mystery video: the solution must follow from clues that are
stated, nothing contradictory, nothing violent or disturbing. Answer ONLY JSON: {"ok": true|false, "problems": ["..."]}."""
         if FICCAO else
         """You are a strict fact-checker for short educational videos. Check every factual claim in the narration
below. Answer ONLY JSON: {"ok": true|false, "problems": ["..."]}. ok=false if any claim is false, exaggerated enough
to mislead, defamatory, or dangerous advice. Simplifications that stay true are fine.""")

norm = lambda w: re.sub(r"[^a-z0-9']+", "", str(w).lower())


def fix_caps(text: str, caps: str) -> str:
    chunks = [c.strip() for c in (caps or "").split("|") if c.strip()]
    if not chunks:
        ws = text.upper().split()
        chunks = [" ".join(ws[i:i + 3]) for i in range(0, len(ws), 3)]
    out = []
    for c in chunks:
        ws = c.split()
        while len(ws) > 3:
            out.append(ws[:2]); ws = ws[2:]
        out.append(ws)
    res = []
    for ws in out:
        stars = [i for i, w in enumerate(ws) if w.startswith("*")]
        ws = [w.lstrip("*") for w in ws]
        k = stars[0] if stars else max(range(len(ws)), key=lambda i: len(re.sub(r"[^A-Z]", "", ws[i].upper())))
        ws[k] = "*" + ws[k]
        res.append(" ".join(w.upper() for w in ws))
    return " | ".join(res)


def titulo_erros(t: str) -> list[str]:
    """Título no padrão vencedor: curto, uma ideia, sem dois-pontos, sem palavras gastas do canal."""
    if not PADRAO:
        return []
    errs = []
    if len(t) > TITULO_MAX:
        errs.append(f"title has {len(t)} characters: rewrite it with at most {TITULO_MAX}")
    if re.search(r"[:()]", t):
        errs.append("title must not have a colon or parentheses: one simple idea")
    bad = [w for w in PADRAO.get("titulo_proibido", []) if w.lower() in t.lower()]
    if bad:
        errs.append("title must not use: " + ", ".join(bad))
    return errs


ABERTURA_FRACA = re.compile(r"^(imagine|did you know|have you ever|picture this|let me tell you|what if i told you|welcome|hey|hi|hello|"
                            r"today|in this (video|short)|here'?s|here is|this is the story|once upon|so,? )\b", re.I)
FRASE_GASTA = ["strangest part", "weirdest part", "craziest part", "it gets worse", "that's not all", "that is not all", "in this video",
               "let's find out", "let us find out", "here's what happens", "here is what happens", "you won't believe",
               "next time you", "follow for more", "stay tuned", "don't forget to"]


def retencao_erros(lines: list[dict]) -> list[str]:
    """Regras medidas em 15/12 (curvas de retenção dos 10 canais): a queda grande é entre 4 s e 12 s, logo depois do gancho,
    e os vídeos em forma de lista perdem gente até o fim. Barra só nas primeiras tentativas (a meta diária vem antes)."""
    errs = []
    if not lines:
        return errs
    t0 = str(lines[0].get("text", "")).strip()
    if len(t0.split()) > 10:
        errs.append(f"line 1 has {len(t0.split())} words: a cold open of at most 9 words")
    if ABERTURA_FRACA.search(t0):
        errs.append("line 1 is a warm-up: open on the most surprising concrete moment itself, already happening")
    parado = [i + 1 for i, l in enumerate(lines[:4]) if (l.get("scene") or {}).get("type") in ("react", "think", "outro")]
    if parado:
        errs.append(f"lines {parado} show only the host (react/think): the first four lines must each show a thing or an event")
    ini = [(l.get("scene") or {}).get("type") for l in lines[:4]]
    if len(set(ini)) < min(4, len(ini)):
        errs.append("the first four lines must use four different scene types")
    texto = " ".join(str(l.get("text", "")) for l in lines).lower().replace("\u2019", "'")
    gastas = [f for f in FRASE_GASTA if f in texto]
    if gastas:
        errs.append("stock phrases are banned (" + "; ".join(gastas) + "): replace each with a specific detail of this story")
    return errs


def validate(d: dict, estrito: bool = True) -> list[str]:
    errs = titulo_erros(str(d.get("title", ""))) if estrito else []
    lines = d.get("lines") or []
    if not L_MIN - 3 <= len(lines) <= L_MAX + 3:
        errs.append(f"{len(lines)} lines (need {L_MIN}-{L_MAX})")
    words = sum(len(l.get("text", "").split()) for l in lines)
    if not W_MIN - 12 <= words <= W_MAX + 12:
        errs.append(f"{words} words: rewrite with {'fewer' if words > W_MAX else 'more'} words, {W_MIN}-{W_MAX} in total, counting every word of every line")
    if estrito:
        errs += retencao_erros(lines)
    types = []
    for i, l in enumerate(lines):
        sc = l.setdefault("scene", {})
        if sc.get("type") not in SCENES:            # e.g. a prop name used as a type: show it in a thought cloud
            if sc.get("type") in PROPS:
                sc["prop"] = sc["prop"] if sc.get("prop") else sc["type"]
            sc["type"] = "think" if i else "react"
        types.append(sc.get("type"))
        p = sc.get("prop")
        if isinstance(p, str) and p not in PROPS:
            sc["prop"] = {"name": "shape", "shape": "oval", "color": "#9C7046"}
        lw = [norm(w) for w in l.get("text", "").split()]
        if norm(sc.get("on", "")) not in lw:
            sc["on"] = max(l.get("text", "x").split(), key=lambda w: len(norm(w)))
        l["caps"] = fix_caps(l.get("text", ""), l.get("caps", ""))
        for k in ("label", "label2", "big", "small"):
            if k in sc and sc[k] is not None:
                sc[k] = str(sc[k])[:14]
    for i, t in enumerate(types[:-1]):               # "outro" só serve na última linha
        if t == "outro":
            lines[i]["scene"]["type"] = types[i] = "react"
    if any(a == b for a, b in zip(types, types[1:])):
        errs.append("same scene type on two lines in a row")
    if len(set(types)) < min(7, max(5, L_MIN // 2)):
        errs.append("too few different scene types")
    if not FICCAO and len(d.get("sources") or []) < 2:
        errs.append("need 2 sources")
    return errs


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tema", default=""); a = ap.parse_args()
    feitos = json.loads((HERE / "feitos.json").read_text()) if (HERE / "feitos.json").exists() else []
    avoid = BANNED + feitos
    ideias = CANAL.get("ideias", "")
    user = (f"Topic: {a.tema}" if a.tema else f"Pick ONE fresh, surprising topic yourself. {ideias}") + \
        "\nAlready made (never repeat, never the same kind of object or the same idea): " + "; ".join(avoid[-80:])
    feedback = ""
    for attempt in range(8):
        d = ask_json(SYSTEM, user + feedback, temperature=0.75)
        errs = validate(d, attempt < 5)   # depois de 5 tentativas o título deixa de barrar (meta diária primeiro)
        if errs:
            feedback = "\n\nYour previous answer was rejected: " + "; ".join(errs) + ". Write a new one that fixes this."
            print(f"try {attempt + 1}: rejected ({'; '.join(errs)})", flush=True); continue
        narr = " ".join(l["text"] for l in d["lines"])
        fc = ask_json(CHECK, f"Channel: {CANAL['nome']}\nTopic: {d.get('topic')}\nNarration: {narr}\nSources given: {d.get('sources')}", temperature=0.1)
        if not fc.get("ok", False):
            feedback = "\n\nFact-check failed: " + "; ".join(fc.get("problems") or ["unclear"]) + ". Fix it (or pick another topic)."
            print(f"try {attempt + 1}: fact-check failed ({feedback.strip()})", flush=True); continue
        vis = CANAL.get("visual", {})
        variante = {"palette": {**vis.get("palette", {}), **random.choice(vis.get("acentos") or [{}])},
                    "host": {**vis.get("host", {}), "room": random.choice(vis.get("salas") or ["window"])},
                    "capY": vis.get("capY", 1400)}
        mus = vis.get("musica", {})
        script = {"visual": variante, "music": mus.get("tipo", "bed"), "tom": random.choice(mus.get("tons", [0, 2, -3])),
                  "bpm": random.choice(mus.get("bpm", [92, 100, 108])),
                  "alvo_s": ALVO, "title": d.get("title", "")[:95], "topic": d.get("topic", ""), "voice": CANAL.get("voz", "am_michael"),
                  "description": d.get("description", ""), "tags": d.get("tags", [])[:15],
                  "speed": 1.05, "lead": 0.08, "outro": 0.3, "gap": 0.2, "music": "bed", "sources": d.get("sources", []),
                  "lines": [{"text": l["text"], "caps": l["caps"], "scene": l["scene"]} for l in d["lines"]],
                  "factcheck": fc}
        (HERE / "script.json").write_text(json.dumps(script, indent=1, ensure_ascii=False))
        print(f"script.json: {script['title']} ({sum(len(l['text'].split()) for l in d['lines'])} words, try {attempt + 1})")
        return
    raise SystemExit("gerar: no valid script after 8 tries")


if __name__ == "__main__":
    main()
