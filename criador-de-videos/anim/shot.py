"""Uma tomada animada: interpreta a spec "anim" (ou converte a spec antiga do Blender) e desenha o quadro no tempo t.

Spec "anim" (campo `anim` de cada tomada no slot-N.plan.json) — ver SPEC_DOC.
"""
from __future__ import annotations
import math
import random
import re
from . import gfx as G
from .gfx import W, H
from . import scenes as S
from . import character as CH
from . import props as P
from . import graphics as GR
from . import fx as FX

POSES = ["stand", "talk", "walk", "run", "panic", "point", "cheer", "celebrate", "wave", "shock", "think", "shrug",
         "facepalm", "hold", "count", "sad", "angry", "type", "sit", "fall"]
CAMERAS = ["push_in", "pull_out", "pan_left", "pan_right", "punch", "track", "shake", "drift"]
FX_TYPES = ["coins_rain", "money_rain", "confetti", "sparkle", "speed_lines", "smoke", "rain", "question", "exclaim",
            "hearts", "zzz", "anger", "idea", "dollar", {"type": "float_text", "text": "+$150"}]

SPEC_DOC = f"""Each shot carries an "anim" object: the 2D animation engine draws exactly this, animated (characters
really walk/run/jump/react, numbers count up, charts grow, the camera moves). It replaces the old "spec".
{{"env": one of {S.ENVS}, "time": "day"|"sunset"|"night",
  "actors": [{{"name": <exact name from characters>, "pose": one of {POSES},
              "expr": one of {CH.EXPRS}, "x": -1..1 (left..right), "to": null or -1..1 (walks/runs there during the shot),
              "facing": 1|-1, "item": null|"cash"|"coin"|"phone"|"bag"|"briefcase"|"laptop"|"sign"|"clipboard"|"receipt"|"card"|"coffee"|"key"|"magnifier",
              "label": text on a held sign/card/clipboard, "talk": true if the character is speaking,
              "look": optional, for extras not in characters (e.g. "red cap, blue shirt, mustache"; "police cap, navy uniform")}}] (0-3),
  "props": [{{"kind": one of {sorted(P.PROPS)}, "x": -1..1, "size": 0.5..2.5, "label": 1-3 words or "",
             "enter": "pop"|"drop"|"slide"|"none", "at": 0..0.8 (when it appears, fraction of the shot)}}] (0-3),
  "graphic": null or ONE explanatory graphic shown big in the top third (this is what makes the video explain things):
     {{"type":"counter","to":3000,"prefix":"$","suffix":"","label":"one castle"}}  number counting up
     {{"type":"equation","items":["$200","-","$50","=","$150"],"label":"profit per rental"}}  math step by step
     {{"type":"bars","values":[10,25,60],"labels":["2019","2021","2023"],"prefix":"$","suffix":"K","title":"revenue"}}
     {{"type":"line","values":[5,4,6,9,14],"title":"price","label":"+180%"}}  line drawing itself (red if it falls)
     {{"type":"compare","left":{{"label":"Rent","value":"$1,500"}},"right":{{"label":"Buy","value":"$2,300"}},"winner":"left"}}
     {{"type":"checklist","items":["Cost","Profit","Busy weeks"]}}   {{"type":"stamp","text":"PAID OFF","color":"green"}}
     {{"type":"icons","n":20,"icon":"coin|cash|house|person|check|box","fill":20,"label":"20 rentals"}}
     {{"type":"progress","value":0.75,"label":"paid back"}}  {{"type":"pie","value":0.3,"label":"saved"}}
     {{"type":"timeline","points":["2001","2005","2016"],"labels":["$2M","near bankrupt","$4B"]}}
     {{"type":"title","text":"RULE #1"}}   optional "at": 0..0.6 delays it, "color": green|red|blue|yellow|purple|orange
  "fx": [] or up to 2 of {FX_TYPES},
  "camera": one of {CAMERAS}, "framing": "wide"|"medium"|"close"}}
Rules: every shot must SHOW the words being said (a character acting it out, or a graphic with the exact number).
Every number, price, % or year spoken gets a graphic (counter/equation/bars/compare...). Characters always DO
something (walk, run, point, react, count money, type, celebrate), never just stand. Use "to" for movement and
"track" camera to follow it. Use stamps for verdicts, compare for A vs B, checklist for steps, timeline for stories over years.
Keep labels 1-3 words. Max 1 graphic per shot; a shot with a graphic keeps characters small at the bottom."""

ENV_MAP = {"apartment": "home", "night_room": "home", "store": "shop", "street": "city", "office": "office",
           "vault": "bank", "studio": "studio", "kitchen": "kitchen"}
PROP_MAP = {"tv_box": "box", "price_tag": "price_tag", "clock": "clock", "phone": "phone", "cart": "cart", "coins": "coins",
            "cash": "money_stack", "piggy_bank": "piggy_bank", "chart_up": "chart_board", "chart_down": "chart_board",
            "gift": "box", "house": "house", "car": "car", "laptop": "laptop", "calendar": "calendar", "sticky_note": "sign",
            "bubble": "sign", "progress_bar": "sign", "bag": "money_stack", "lightbulb": "sign", "trophy": "trophy",
            "warning": "sign", "card": "sign", "safe": "safe"}
POSE_MAP = {"stand": "talk", "wave": "wave", "point": "point", "cheer": "cheer", "think": "think", "shrug": "shrug",
            "hold": "hold", "facepalm": "facepalm", "walk": "walk", "sit": "sit"}
EXPR_MAP = {"neutral": "neutral", "happy": "happy", "grin": "grin", "worried": "worried", "shocked": "shocked",
            "angry": "angry", "smirk": "smirk", "sad": "sad", "love": "love", "confused": "confused", "sleepy": "sleepy",
            "determined": "determined"}

NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
             "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
             "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100}
SCALE = {"hundred": 1e2, "thousand": 1e3, "million": 1e6, "billion": 1e9, "k": 1e3, "m": 1e6, "b": 1e9}


def find_number(words: str):
    """Primeiro número falado na frase -> (valor, prefixo, sufixo) ou None. Lê '$3,000', '40%', 'two million dollars'."""
    s = words.lower()
    m = re.search(r"(\$)?(\d[\d,]*\.?\d*)\s*(%|percent|k\b|thousand|million|billion)?", s)
    if m and not (len(m.group(2)) == 4 and m.group(2).startswith(("19", "20")) and not m.group(1)):
        v = float(m.group(2).replace(",", "") or 0)
        unit = m.group(3) or ""
        pre = "$" if m.group(1) or re.search(r"dollar", s[m.end():m.end() + 12]) else ""
        if unit in ("%", "percent"):
            return v, "", "%"
        v *= SCALE.get(unit.replace("thousand", "thousand"), 1) if unit else 1
        return v, pre, ""
    toks = re.findall(r"[a-z]+", s)
    for i, w in enumerate(toks):
        if w in NUM_WORDS:
            v = NUM_WORDS[w]
            j = i + 1
            if j < len(toks) and toks[j] in NUM_WORDS and NUM_WORDS[toks[j]] < 10 and v >= 20:
                v += NUM_WORDS[toks[j]]; j += 1
            while j < len(toks) and toks[j] in ("hundred", "thousand", "million", "billion"):
                v *= SCALE[toks[j]]; j += 1
            rest = " ".join(toks[j:j + 3])
            if v < 2 and not re.search(r"hundred|thousand|million|billion|dollar|percent", rest):
                continue
            pre = "$" if "dollar" in rest or "bucks" in rest else ""
            suf = "%" if "percent" in rest else ""
            return v, pre, suf
    return None


def find_year(words: str):
    m = re.search(r"\b(19[5-9]\d|20[0-4]\d)\b", words)
    return m.group(1) if m else None


def auto_graphic(words: str):
    n = find_number(words)
    if n:
        v, pre, suf = n
        return {"type": "counter", "to": v, "prefix": pre, "suffix": suf}
    y = find_year(words)
    if y:
        return {"type": "title", "text": y, "color": "yellow"}
    return None


def from_old_spec(spec: dict, words: str, idx: int) -> dict:
    """Converte a spec antiga (Blender) para a do motor 2D, para planos já preenchidos no formato antigo."""
    spec = spec or {}
    env = ENV_MAP.get(spec.get("env"), "studio")
    time = spec.get("time", "day")
    if spec.get("env") == "night_room":
        time = "night"
    if spec.get("env") == "street":
        env = ["city", "suburb", "street_market"][idx % 3]
    actors = []
    for c in (spec.get("characters") or [])[:3]:
        pose = POSE_MAP.get(c.get("pose"), "talk")
        item = {"money": "cash", "note": "sign"}.get(c.get("item"), c.get("item"))
        if item and pose in ("talk", "stand"):
            pose = "hold"
        actors.append({"name": c.get("name"), "pose": pose, "expr": EXPR_MAP.get(c.get("expression"), "neutral"),
                       "x": float(c.get("x", 0)), "facing": c.get("facing", 1), "item": item})
    props = []
    for p in (spec.get("props") or [])[:3]:
        kind = PROP_MAP.get(p.get("kind"), "sign")
        props.append({"kind": kind, "x": float(p.get("x", 0.5)), "size": min(float(p.get("size", 1)), 1.8) * 0.9,
                      "label": p.get("label", ""), "enter": "pop", "at": 0.05})
    g = auto_graphic(words)
    kw = next(((p_, e_) for pat, p_, e_ in KW_POSE if re.search(pat, words.lower())), None)
    for k, a in enumerate(actors):           # a spec antiga era parada: dá ação a partir da fala
        if kw and a["pose"] in ("talk", "hold", "stand") and k == 0:
            a["pose"], a["expr"] = kw[0], (a["expr"] if a["expr"] != "neutral" else kw[1])
            if a["pose"] in ("run", "walk"):
                a["x"], a["to"] = (-0.9, 0.5) if idx % 2 == 0 else (0.9, -0.5)
                a.pop("facing", None)
            if a["pose"] == "count" and not a.get("item"):
                a["item"] = "cash"
        elif a["pose"] in ("talk", "stand") and k == 0:
            a["pose"] = ["point", "talk", "think", "shrug"][idx % 4]
    fx = [f for pat, f in KW_FX if re.search(pat, words.lower())][:1]
    if not g and re.search(r"\b(but|never|mistake|wrong|lost|lose|broke|scam|trap)\b", words.lower()) and idx % 2:
        g = {"type": "stamp", "text": re.search(r"\b(but|never|mistake|wrong|lost|lose|broke|scam|trap)\b", words.lower()).group(1).upper() + "!", "color": "red"}
    if idx == 0 and not g and not fx:
        fx = ["sparkle"]
    fr = spec.get("framing", "medium")
    cam = "punch" if idx == 0 or (g and g.get("type") == "stamp") else ["push_in", "pan_right", "pull_out", "pan_left", "drift"][idx % 5]
    return {"env": env, "time": time, "actors": actors, "props": [] if g else props, "graphic": g, "fx": fx,
            "camera": cam, "framing": {"top_down": "wide", "low_angle": "close"}.get(fr, fr)}


class Shot:
    def __init__(self, shot: dict, characters: list, palette: dict, looks: dict, seed: int = 0):
        self.s = shot
        a = shot.get("anim")
        if not a:
            a = from_old_spec(shot.get("spec"), shot.get("text", ""), shot.get("index", 0)) if shot.get("spec") \
                else auto_anim(shot, [], [n for n in looks if n != "_default"])
        self.a = a
        self.dur = max(shot["end"] - shot["start"], 0.2)
        self.pal = palette
        self.looks = looks
        self.seed = seed
        self.rnd = random.Random(seed)
        cam = a.get("camera") or shot.get("camera_anim") or ["push_in", "pull_out", "pan_left", "pan_right", "drift"][seed % 5]
        if cam not in CAMERAS:
            cam = {"tilt_up": "push_in", "tilt_down": "pull_out", "push_in_left": "pan_left", "push_in_right": "pan_right"}.get(cam, "push_in")
        if any(x.get("to") is not None for x in a.get("actors", [])) and cam not in ("shake", "punch"):
            cam = "track" if a.get("camera") in (None, "track") else cam
        self.cam = cam
        self.graphic = a.get("graphic")
        self.actors = a.get("actors") or []
        self.props = a.get("props") or []
        self.fx = (a.get("fx") or [])[:2]
        fr = a.get("framing", "medium")
        if self.graphic:
            fr = "graphic"
        self.framing = fr

    # -------- câmera --------
    def camera(self, t):
        u = t / self.dur
        e = G.ease_in_out(u)
        base = {"wide": 0.88, "medium": 1.0, "close": 1.32, "graphic": 1.0}.get(self.framing, 1.0)
        cy = {"close": S.GY - 640, "graphic": H / 2, "wide": H / 2 - 20}.get(self.framing, H / 2 + 40)
        cx = W / 2
        if self.framing == "close" and self.actors:
            cx = W / 2 + float(self.actors[0].get("x", 0)) * 380 * 0.85
        z = base
        c = self.cam
        if c == "push_in":
            z = base * (1 + 0.1 * e)
        elif c == "pull_out":
            z = base * (1.1 - 0.1 * e)
        elif c == "pan_left":
            cx += 70 - 140 * e; z = base * 1.06
        elif c == "pan_right":
            cx += -70 + 140 * e; z = base * 1.06
        elif c == "punch":
            k = G.ease_out(t / 0.22)
            z = base * (1.22 - 0.2 * k + 0.04 * e)
        elif c == "track" and self.actors:
            ax = self.actor_x(self.actors[0], t)
            cx = W / 2 + (ax - W / 2) * 0.75; z = base * 1.04
        elif c == "shake":
            z = base * 1.05
            cx += 9 * math.sin(t * 47); cy += 7 * math.cos(t * 39)
        else:
            z = base * (1.02 + 0.03 * math.sin(u * 3)); cx += 20 * math.sin(u * 2)
        if self.framing == "graphic":
            z = min(z, 1.06)
        return S.Cam(z, cx, cy)

    def actor_x(self, a, t):
        x0 = float(a.get("x", 0))
        to = a.get("to")
        if to is None:
            return W / 2 + x0 * 400
        k = G.ease_in_out(t / self.dur) if a.get("pose") not in ("run", "panic") else min(t / self.dur * 1.05, 1)
        return W / 2 + (x0 + (float(to) - x0) * k) * 400

    # -------- quadro --------
    def draw(self, cv, t: float):
        cam = self.camera(t)
        S.draw_env(cv, self.a.get("env", "studio"), self.a.get("time", "day"), self.pal, t + self.seed * 0.37, cam)
        cv.save(); cam.apply(cv, 1.0)
        small = 1.0 if self.graphic else 1.42
        for i, p in enumerate(self.props):
            at = float(p.get("at", 0.0)) * self.dur
            u = t - at
            if u < 0:
                continue
            enter = p.get("enter", "pop")
            x = W / 2 + float(p.get("x", 0.5)) * 400
            y = S.GY - 10
            s = float(p.get("size", 1.0)) * min(small, 1.15)
            k = 1.0
            if enter == "pop":
                k = G.back_out(u / 0.3)
            elif enter == "drop":
                y -= 900 * (1 - G.ease_out(u / 0.35)) ** 2 if u < 0.35 else 0
                if 0.35 <= u < 0.5:
                    y += 10 * math.sin((u - 0.35) * 40)
            elif enter == "slide":
                x += (W) * (1 - G.ease_out(u / 0.35)) * (1 if p.get("x", 0.5) >= 0 else -1)
            cv.save(); cv.translate(x, y); cv.scale(max(k, 0.01), max(k, 0.01))
            P.draw_prop(cv, p.get("kind", "box"), 0, 0, s, p.get("label", ""), None, t)
            cv.restore()
        heads = []
        order = sorted(range(len(self.actors)), key=lambda i: -float(self.actors[i].get("depth", 0)))
        for i in order:
            a = self.actors[i]
            if a.get("look"):
                key = "look:" + a["look"]
                if key not in self.looks:
                    self.looks[key] = CH.parse_look(a["look"], i + 2)
                look = self.looks[key]
            else:
                look = self.looks.get(a.get("name")) or self.looks.get("_default")
            x = self.actor_x(a, t)
            pose = a.get("pose", "talk")
            if a.get("to") is not None and pose not in ("walk", "run", "panic", "chase"):
                pose = "walk"
            if a.get("to") is not None and abs(float(a["to"]) - float(a.get("x", 0))) < 0.05:
                pose = a.get("pose", "talk")
            facing = a.get("facing")
            if facing is None:
                facing = 1 if (a.get("to") is not None and float(a["to"]) > float(a.get("x", 0))) or float(a.get("x", 0)) < 0 else -1
            d = float(a.get("depth", 0))
            crowd = 0.82 if len(self.actors) >= 3 else 1.0
            sc = small * crowd * float(a.get("scale", 1.0)) * (1 - 0.25 * d)
            info = CH.draw(cv, x, S.GY - 6 - d * 60, look, pose, a.get("expr", "neutral"), t + i * 0.7, int(facing), sc,
                           a.get("item"), a.get("label", ""), bool(a.get("talk")), seed=self.seed + i * 1.3)
            heads.append(info["head"])
        cv.restore()
        # cabeças em coordenadas de tela, para os símbolos
        heads_s = [((hx - cam.cx) * cam.z + W / 2, (hy - cam.cy) * cam.z + H / 2) for hx, hy in heads]
        for j, f in enumerate(self.fx):
            FX.draw(cv, f, t, self.dur, heads_s, self.seed + j)
        if self.graphic:
            GR.draw(cv, self.graphic, t, self.dur, self.pal.get("accent"))


KW_ENV = [("office|boss|job|salary|meeting|company|startup|ceo|employee", "office"),
          ("house|home|rent|apartment|mortgage|couch|family", "home"), ("store|shop|customer|sell|product|retail", "shop"),
          ("bank|loan|interest|debt|credit|savings|vault|account", "bank"), ("warehouse|inventory|stock|ship|amazon|box", "warehouse"),
          ("kitchen|food|cook|restaurant|coffee|pizza|burger", "kitchen"), ("market|stand|stall|street food", "street_market"),
          ("city|wall street|downtown|invest|stock market", "city"), ("park|walk|weekend|backyard|outside", "park"),
          ("neighbor|suburb|car|drive|garage", "suburb")]
KW_POSE = [("run|rush|race|chase|escape|fast", "run", "determined"), ("walk|went|go|enter|arrive|drive", "walk", "neutral"),
           ("lost|lose|broke|debt|fail|crash|bankrupt|mistake", "facepalm", "worried"), ("shock|suddenly|wow|insane|crazy", "shock", "shocked"),
           ("profit|made|earn|paid off|rich|win|million|success|double", "cheer", "excited"), ("why|how|what if|wonder|question|think", "think", "confused"),
           ("money|cash|dollar|pay|price|cost|\\$", "count", "greedy"), ("angry|hate|scam|fraud|unfair", "angry", "angry"),
           ("sad|cry|alone|nothing|zero", "sad", "sad"), ("comment|follow|subscribe|tell me", "wave", "grin"),
           ("here's|first|second|rule|step|so|because", "point", "determined")]
KW_FX = [("rain|storm|bad month", "rain"), ("profit|rich|million|paid off|win", "coins_rain"), ("idea|realized|trick|secret", "idea"),
         ("why|how|what|question", "question"), ("but|warning|danger|careful|risk", "exclaim"), ("run|fast|quick|rush", "speed_lines")]


def auto_anim(shot: dict, beats: list, names: list) -> dict:
    """Palpite de tomada a partir das palavras e da ideia visual do roteirista (a sessão deve reescrever)."""
    words = shot.get("text", "")
    b = beats[shot.get("beat", 0)] if beats and shot.get("beat", 0) < len(beats) else {}
    ctx = (words + " " + (b.get("visual") or "")).lower()
    i = shot.get("index", 0)
    env = next((e for pat, e in KW_ENV if re.search(pat, ctx)), S.ENVS[i % len(S.ENVS)])
    pose, expr = next(((p, e) for pat, p, e in KW_POSE if re.search(pat, words.lower())), (["talk", "point", "hold", "think"][i % 4], "neutral"))
    who = names[0] if names else None
    if names and len(names) > 1 and i % 3 == 2:
        who = names[1]
    actor = {"name": who, "pose": pose, "expr": expr, "x": [-0.35, 0.3, 0.0, -0.5][i % 4]}
    if pose in ("run", "walk"):
        actor["x"], actor["to"] = (-0.9, 0.5) if i % 2 == 0 else (0.9, -0.5)
    if pose == "count":
        actor["item"] = "cash"
    g = auto_graphic(words)
    fx = [f for pat, f in KW_FX if re.search(pat, words.lower())][:1]
    if i == 0 and not g:
        cam = "punch"
    else:
        cam = ["push_in", "pan_right", "pull_out", "pan_left"][i % 4]
    return {"env": env, "time": "day" if i % 5 else "sunset", "actors": [actor] if who else [], "props": [],
            "graphic": g, "fx": fx, "camera": cam, "framing": ["medium", "close", "wide"][i % 3] if not g else "medium"}
