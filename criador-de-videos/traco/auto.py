"""From text to a drawable beat.

Two ways, same output (a beat dict for traco.render_beat):
  direct(beats, characters, ask_json)   one LLM call per ~30 beats (Gemini, free tier) acting as "director";
                                        any beat the LLM gets wrong falls back to the rule below.
  beat_from_text(scene, ...)            keyword rules only, no network. Always works.

Character looks never come from the LLM: looks_from_cast() derives them from the name plus the
script's one-line "look", deterministically, so a character is identical in every still and video.
"""
import hashlib
import json
import re

from . import cenas, objetos
from .boneco import EXPR, POSES, auto_look

FEMALE = set("""anna ana maria mary sarah sara emma olivia mia sophia sofia lena maya emily lily lucy grace chloe zoe
nina eva julia laura linda karen susan lisa jessica jennifer ashley amanda rachel megan hannah kate katie claire
alice ruth helen diana dana carla rosa elena irene jane joan amy kim tina rita nora ivy priya aisha fatima mei yuki
hana clara bella stella ella ava isla ruby molly daisy carmen lucia marta paula bruna camila beatriz""".split())

_COLORS = {"red": (214, 64, 60), "green": (46, 160, 92), "blue": (60, 120, 214), "yellow": (236, 180, 40),
           "orange": (240, 140, 50), "purple": (150, 84, 200), "pink": (236, 110, 160), "teal": (40, 170, 170),
           "black": (44, 44, 52), "white": (240, 240, 240), "gray": (130, 130, 140), "grey": (130, 130, 140),
           "brown": (120, 80, 50), "blonde": (214, 170, 78), "blond": (214, 170, 78), "ginger": (176, 72, 44),
           "silver": (170, 170, 180), "gold": (236, 190, 60)}


def _color_near(text, word):
    m = re.search(r"(\w+)[ -]+(?:\w+[ -]+)?" + word, text)
    if m and m.group(1) in _COLORS:
        return _COLORS[m.group(1)]
    return None


MALE = set("""james john robert michael david william richard joseph thomas charles daniel matthew anthony mark paul
steven andrew kenneth joshua kevin brian george edward ronald timothy jason jeffrey ryan jacob gary nicholas eric
jonathan stephen larry justin scott brandon benjamin samuel frank gregory raymond patrick jack dennis jerry tyler
aaron jose adam henry nathan douglas zachary peter kyle walter ethan jeremy harold keith christian roger noah
gerald carl terry sean austin arthur lawrence jesse dylan bryan joe jordan billy bruce albert willie gabriel logan
alan juan wayne roy ralph randy eugene vincent russell elijah louis bobby philip johnny marco dave tom ben sam max
leo luke liam owen oscar omar raj ravi ken hiro carlos pedro luis diego owner reggie pilar theo felix hugo ivan
marcus darius malik andre tony mike nick rick rob bob bill jim tim dan ed al""".split())


def look_for(name, desc="", gender=None):
    """Fixed look for a character: name hash for the base, script description for the details."""
    d = (desc or "").lower()
    first = _short(name) if name else ""
    if gender in ("m", "f"):
        pass
    elif re.search(r"\b(she|her|woman|girl|wife|mother|mom|daughter|sister|aunt|grandma|lady)\b", d) or first in FEMALE:
        gender = "f"
    elif re.search(r"\b(he|his|man|boy|husband|father|dad|son|brother|uncle|grandpa|mustache|moustache|beard|bald|mr)\b",
                   d + " " + name.lower().replace(".", " ")) or first in MALE:
        gender = "m"
    look = auto_look(name, gender)
    for pat, hair in ((r"ponytail", "ponytail"), (r"\bbun\b", "bun"), (r"\bbob\b", "bob"),
                      (r"long\b[\w ,-]{0,14}hair|braids|long-haired", "long"), (r"curly|curls|afro", "curly"),
                      (r"\bbald", "bald"), (r"spiky|messy", "spiky"), (r"short\b[\w ,-]{0,14}hair", "short"),
                      (r"side[- ]part|neat hair|combed", "side")):
        if re.search(pat, d):
            look["hair"] = hair
            break
    m = re.search(r"\b(%s)\b[\w -]{0,10}\b(hair|braids|curls|ponytail|bun|bob)\b" % "|".join(_COLORS), d)
    if m:
        look["hair_color"] = _COLORS[m.group(1)]
    faces = [f for f in ("mustache", "glasses", "beard") if f in d or (f == "mustache" and "moustache" in d)]
    if faces:
        look["face"] = faces
    for key, neck in (("bow tie", "bow"), ("bowtie", "bow"), ("scarf", "scarf"), ("necklace", "necklace"),
                      ("stethoscope", "stetho"), ("tie", "tie")):
        if re.search(r"\b" + key + r"\b", d):
            look["neck"] = neck
            c = _color_near(d, key.split()[-1])
            if c:
                look["neck_color"] = c
            break
    for key, hat in (("hard hat", "hardhat"), ("helmet", "hardhat"), ("beanie", "beanie"), ("graduation", "grad"),
                     ("crown", "crown"), ("cap", "cap"), ("hat", "cap")):
        if re.search(r"\b" + key + r"\b", d):
            look["hat"] = hat
            c = _color_near(d, key.split()[-1])
            if c:
                look["hat_color"] = c
            break
    if re.search(r"\b(kid|child|boy|girl|son|daughter|teen)\b", d):
        look["scale"] = 0.78
    if re.search(r"\b(old|elderly|grandpa|grandma|gray|grey|retired)\b", d) and "hair_color" in look:
        look["hair_color"] = (170, 170, 178)
    return look


def looks_from_cast(characters, genders=None):
    """characters: [{"name", "look"}] (script format) or {name: look_dict}. Returns {name: look_dict}.
    genders: optional {name: "m"|"f"} for names the rules cannot tell (e.g. from the director call)."""
    genders = genders or {}
    if isinstance(characters, dict):
        return {k: (v if isinstance(v, dict) else look_for(k, str(v))) for k, v in characters.items()}
    out = {}
    for c in characters or []:
        if isinstance(c, dict) and c.get("name"):
            out[c["name"]] = look_for(c["name"], c.get("look", ""), c.get("gender") or genders.get(c["name"]))
    return out


# ---------------------------------------------------------------- keyword rules
SCENE_KW = [
    ("hospital", r"hospital|doctor|clinic|nurse|emergency room"),
    ("bakery", r"bakery|baker\b|bread|pastry|pastries|croissant|donut|cupcake|cake shop|deli\b|food shop"),
    ("restaurant", r"restaurant|diner|dinner (table|date)|waiter|waitress|menu\b|steak|pizzeria"),
    ("warehouse", r"warehouse|garage|storage|stockroom|inventory|pallet|factory|workshop|loading dock"),
    ("meeting_room", r"meeting room|conference|boardroom|investors?|pitch|presentation|board meeting|partners"),
    ("home_office", r"home office|works? from home|side hustle|freelanc|at (his|her|their) desk at home|spare room"),
    ("market", r"market stall|farmers'? market|street market|stall\b|vendor|flea market|bazaar|food truck"),
    ("car_dealer", r"dealership|car dealer|car lot|showroom|test drive"),
    ("bank", r"\bbank\b|loan officer|teller|vault|mortgage|credit union"),
    ("classroom", r"class|school|college|universit|teacher|professor|lecture|seminar|course|workshop"),
    ("store", r"store|shop|supermarket|grocer|mall|checkout|aisle|shelf|shelves|cashier"),
    ("cafe", r"caf[eé]|coffee shop|restaurant|diner|\bbar\b|bakery|lunch with|dinner with"),
    ("kitchen", r"kitchen|cook|breakfast|fridge|stove|noodle|ramen|dishes"),
    ("bedroom", r"bedroom|\bbed\b|wakes|waking|asleep|sleep|alarm|pillow|3 ?am|lies awake"),
    ("office", r"office|desk|boss|cubicle|meeting|cowork|colleague|manager|at work|workplace|interview|laptop"),
    ("park", r"\bpark\b|bench|jog|picnic|\btrees?\b|garden|lake|hik"),
    ("street", r"street|sidewalk|city|downtown|outside|bus stop|crosswalk|neighbou?rhood|walks? (home|to)|driveway"),
    ("living_room", r"living room|sofa|couch|\btv\b|apartment|at home|home|house"),
    ("studio", r"chart|graph|diagram|numbers|compar|timeline|calculat|equation|split screen"),
]
POSE_KW = [
    ("cheer", r"celebrat|cheer|jump|ownery|wins?\b|won\b|thrilled|ecstatic"),
    ("facepalm", r"facepalm|regret|head in (his|her|their) hands|embarrass|groan|cringe|buries"),
    ("run", r"\bruns?\b|running|rush|chase|flee|hurr|sprint|dash"),
    ("type", r"typing|types|laptop|computer|spreadsheet|keyboard|works? at (a|his|her|the) desk|codes?\b"),
    ("phone", r"phone call|on the phone|calls?\b|answers the phone|hangs up|dial"),
    ("beg", r"\bbegs?\b|plead|asks? for (a|more|help|money)|desperate"),
    ("shrug", r"shrug|no idea|doesn'?t know|clueless|whatever"),
    ("think", r"think|wonder|ponder|consider|calculat|doubt|hesitat|decid|weigh|stares? at|looks? at|studies|reads?"),
    ("point", r"points?\b|pointing|accus|blames?|shows the way"),
    ("point_up", r"explains?|teach|lectur|announce|rule|lesson|remember"),
    ("sit", r"\bsits?\b|sitting|seated|on the (couch|sofa|bench|chair)|waiting room"),
    ("carry", r"carr(y|ies)|moving boxes|lifts?|delivers?"),
    ("show", r"shows?|presents?|reveals?|holds? up|hands? (over|him|her|them)|offers?|gives?|pays?|signs?"),
    ("crossed", r"arms crossed|refus|skeptic|stern|unimpressed|suspicious"),
    ("stop", r"\bstops?\b|reject|declin|says no|turns? (it|him|her) down|block"),
    ("wave", r"waves?|greets?|hello|goodbye|welcom"),
    ("walk", r"walks?|leaves|leaving|arrives?|enters?|heads? (to|home|out)|strolls?|commut"),
    ("slump", r"slump|defeat|exhaust|depress|hopeless|broke\b|drained|overwhelm|tired|sighs?"),
    ("hips", r"confident|proud|hands on hips|stands tall|determined|ready"),
    ("open", r"smil|happy|relie|excit|grateful|opens? (his|her|their) arms|free at last"),
]
EXPR_KW = [
    ("joy", r"celebrat|cheer|laugh|thrilled|ecstatic|overjoyed|wins?\b"),
    ("cry", r"\bcry|cries|crying|tears|sobb"),
    ("scared", r"scared|terrif|panic|horrif|fear"),
    ("shocked", r"shock|stunn|surpris|gasp|can'?t believe|jaw|wide[- ]eyed|astonish"),
    ("angry", r"angry|furious|yell|shout|rage|mad\b|fum|outrag"),
    ("annoyed", r"annoy|irritat|frustrat|unimpressed|skeptic|rolls? (his|her|their) eyes|stern|suspicious"),
    ("worried", r"worr|anxi|nervous|stress|sweat|uneasy|debt|overdue|bills? pil"),
    ("sad", r"\bsad|defeat|depress|hopeless|disappoint|regret|lonely|broke\b|slump"),
    ("tired", r"tired|exhaust|drained|sleepless|yawn"),
    ("smug", r"smug|smirk|sly|brag|shows? off|flaunt"),
    ("thinking", r"think|wonder|ponder|consider|calculat|hesitat|decid|weigh"),
    ("confused", r"confus|puzzl|no idea|doesn'?t (know|understand)|lost\b"),
    ("determined", r"determin|focus|resolv|decides to|gets to work|disciplin|commit"),
    ("proud", r"proud|satisf|accomplish|confident|calm|peace|content"),
    ("happy", r"smil|happy|relie|excit|grateful|glad|cheerful|friendly|hope"),
]
ITEM_KW = [
    ("cash", r"cash|bills\b|banknote|wad|stack of money|dollars in hand|paycheck|pay check|envelope of money|tips?\b"),
    ("wallet", r"wallet|purse"),
    ("card", r"credit card|debit card|\bcard\b"),
    ("paper", r"\bbill\b|receipt|letter|contract|statement|invoice|document|paper|notice|form\b|resume|report|budget|list\b"),
    ("phone", r"phone|app\b|notification|text message"),
    ("briefcase", r"briefcase|suitcase"),
    ("bag", r"shopping bags?|groceries|\bbags?\b"),
    ("cup", r"coffee|latte|cup\b|mug"),
    ("box", r"\bbox(es)?\b|package|parcel"),
    ("key", r"\bkeys?\b"),
    ("piggy", r"piggy bank"),
    ("coin", r"\bcoins?\b|penny|pennies"),
    ("chart_up", r"holds? (up )?a (rising|growing) chart"),
]
PROP_KW = [
    ("calendar", r"calendar|deadline|due date|months? (later|pass)|every month|years? later|weeks? later"),
    ("cash_register", r"cash register|\btill\b|register\b|checkout|sales come in|first sale"),
    ("car", r"\bcar\b|truck|suv|sedan|vehicle"),
    ("house", r"\bhouse\b|new home|property|real estate"),
    ("money_pile", r"pile of (money|cash)|stacks? of (cash|money|bills)|fortune|millions?|savings grow|nest egg|jackpot"),
    ("piggy_bank", r"piggy bank|savings jar"),
    ("safe", r"\bsafe\b|vault|emergency fund"),
    ("chart_up", r"(rising|growing|upward) (chart|graph|line)|chart (going|goes|climbing) up|grows?|compound|profit|returns? (rise|grow)|climbs?"),
    ("chart_down", r"(falling|dropping|downward) (chart|graph|line)|chart (going|goes) down|crash|plummet|collaps|losses|drops?\b"),
    ("atm", r"\batm\b|cash machine"),
    ("cart", r"shopping cart|trolley"),
    ("tv", r"\btv\b|television|news\b"),
    ("boxes", r"moving boxes|cardboard boxes|inventory|packages"),
]
FX_KW = [
    ("idea", r"idea|realiz|lightbulb|light bulb|figures? (it )?out|epiphany|aha"),
    ("money_rain", r"jackpot|windfall|bonus|millionaire|payday|money rain|raining money|rich\b"),
    ("storm", r"stress|overwhelm|anxi|panic|debt|dread|crisis|spiral"),
    ("question", r"confus|puzzl|why\b|how\b|wonder|doubt"),
    ("exclaim", r"shock|surpris|sudden|alarm|urgent|warning"),
    ("hearts", r"\blove|in love|date\b|wedding|kiss"),
    ("zzz", r"asleep|sleeping|snor|nap\b"),
    ("sparkle", r"brand[- ]new|shiny|sparkl|gleam|luxur|dream"),
    ("shine", r"triumph|finally|freedom|success|achiev|goal"),
]


def _short(name):
    """'Mr. Pilar, the coffee shop owner' -> 'pilar' (the word the script uses in scene descriptions)."""
    words = [w for w in re.findall(r"[a-zA-Z']+", name.split(",")[0]) if w.lower() not in ("mr", "mrs", "ms", "dr", "the")]
    return (words[0] if words else name).lower()


def _first(table, text, default=None):
    for name, pat in table:
        if re.search(pat, text):
            return name
    return default


def beat_from_text(scene, characters=None, label=None, say="", index=0, prev_scene=None):
    """Keyword rules: English scene description -> beat dict."""
    t = " " + (scene or "").lower() + " "
    full = t + " " + (say or "").lower()
    names = list(characters.keys()) if isinstance(characters, dict) else [c["name"] for c in (characters or [])]
    present = [n for n in names if re.search(r"\b" + re.escape(_short(n)) + r"\b", t)]
    if not present and names:
        present = [names[0]]
    if not present:
        present = ["Someone"]
    present = present[:3]
    sc = _first(SCENE_KW, t) or prev_scene or _first(SCENE_KW, full) or "living_room"
    time = "night" if re.search(r"night|midnight|late|evening|dark|3 ?am|moon", t) else (
        "sunset" if re.search(r"sunset|dusk|dawn|sunrise|golden hour", t) else "day")
    pose = _first(POSE_KW, t) or _first(POSE_KW, full, "stand")
    expr = _first(EXPR_KW, t) or _first(EXPR_KW, full, "neutral")
    item = _first(ITEM_KW, t)
    if pose == "phone":
        item = "phone"
    elif pose in ("think", "facepalm", "type", "cheer", "run", "crossed", "shrug", "beg"):
        item = None
    actors = [{"name": present[0], "pose": pose, "expr": expr, "item": item}]
    react = {"joy": ("open", "happy"), "angry": ("stop", "worried"), "sad": ("stand", "sad"),
             "cry": ("beg", "worried"), "shocked": ("stand", "shocked"), "smug": ("crossed", "annoyed"),
             "worried": ("think", "thinking"), "happy": ("wave", "happy")}
    for i, n in enumerate(present[1:]):
        p, e = react.get(expr, ("hips" if i == 0 else "stand", "neutral"))
        actors.append({"name": n, "pose": p, "expr": e})
    props = []
    pk = _first(PROP_KW, t)
    if pk and not (pk == "car" and sc == "car_dealer"):
        props.append({"type": pk})
    fx = []
    f = _first(FX_KW, t)
    if f:
        fx.append(f)
    h = int(hashlib.md5(((scene or "") + str(index)).encode()).hexdigest(), 16)
    framing = ["wide", "medium", "wide", "medium", "close", "wide"][(index + h) % 6]
    if len(actors) > 1 and framing == "close":
        framing = "medium"
    if props or pose in ("run", "walk", "cheer", "sit", "type", "carry"):
        framing = "wide"
    beat = {"scene": sc, "time": time, "framing": framing, "actors": actors, "props": props, "fx": fx}
    if label:
        beat["label"] = label if isinstance(label, dict) else {"text": str(label)}
    return beat


# ---------------------------------------------------------------- LLM director
def director_prompt():
    return f"""You are the art director of a stick-figure storytelling channel. Each beat of the script becomes ONE
still illustration. For every beat choose what to draw, using ONLY these values.

scene: {", ".join(sorted(cenas.SCENES))}  ("studio" = clean backdrop for numbers and ideas)
time: day, sunset, night
framing: wide (full bodies, use for action and 2+ people), medium (waist up), close (one face, strong emotion)
pose: {", ".join(POSES)}
expr: {", ".join(EXPR)}
item (held in the hand, optional): {", ".join(objetos.ITEMS)}
props (stand in the scene, 0 to 2): {", ".join(objetos.PROPS)}
fx (0 or 1): {", ".join(["question", "exclaim", "idea", "hearts", "zzz", "storm", "sparkle", "arrow_up", "arrow_down", "money_rain", "shine"])}

Rules:
- Only use character names from the cast. 1 or 2 actors per beat (3 at most). The first actor is the focus.
- The picture must show what the narration says in that beat: the right place, the action as a pose, the feeling
  as an expression, the object in the hand. People react to each other: give every actor a fitting pose and expr.
- Keep the same scene while the story stays in the same place, change it when the story moves.
- Vary framing: never the same framing more than 2 beats in a row; use close for the strongest emotions.
- Never repeat the exact same pose + expr + scene in consecutive beats.
- "x" is optional (-1 left edge to 1 right edge). "facing" is optional ("left"/"right"); people face each other.
- Long videos: whenever two cast members are in the moment, show both, reacting to each other. Show the idea of the
  beat with a prop or item (chart_up/chart_down for results, calendar for time passing, paper for an invoice or
  contract, cash_register for sales, wallet for being broke, money_pile for savings).
- The same scene + framing + pose combination must not come back within 6 beats: move people (x), change framing,
  time of day, pose or prop.
- props only when the narration or scene names that object. Never add table or chair: seated poses bring their own.
- item must be something the character really holds in that beat; leave it out otherwise.
- Do not write "label": labels come from the script.

Answer JSON only: {{"beats": [{{"i": 0, "scene": "...", "time": "day", "framing": "wide",
"actors": [{{"name": "...", "pose": "...", "expr": "...", "item": "cash"}}], "props": [{{"type": "car"}}], "fx": []}}]}}
with exactly one entry per input beat, same "i". Also add "cast": [{{"name": "...", "gender": "m" or "f"}}] for every
cast member."""


def direct(beats, characters, ask_json=None, chunk=30, log=None, genders=None):
    """beats: [{"say", "scene", "label"}] -> list of drawable beats (same order, same length).
    If `genders` is a dict it receives {name: "m"|"f"} as told by the director."""
    names = list(characters.keys()) if isinstance(characters, dict) else [c["name"] for c in (characters or [])]
    out = [None] * len(beats)
    if ask_json:
        system = director_prompt()
        for a in range(0, len(beats), chunk):
            part = beats[a:a + chunk]
            user = "Cast: %s\n\nBeats:\n%s" % (json.dumps(names), json.dumps(
                [{"i": a + j, "say": b.get("say", ""), "scene": b.get("scene", "")} for j, b in enumerate(part)],
                ensure_ascii=False))
            try:
                res = ask_json(system, user)
                rows = res.get("beats", []) if isinstance(res, dict) else res
                if isinstance(res, dict) and isinstance(genders, dict):
                    for cm in res.get("cast") or []:
                        for n in names:
                            if isinstance(cm, dict) and _short(str(cm.get("name", ""))) == _short(n) and \
                                    cm.get("gender") in ("m", "f"):
                                genders.setdefault(n, cm["gender"])
                for r in rows if isinstance(rows, list) else []:
                    if not isinstance(r, dict):
                        continue
                    i = r.get("i")
                    if isinstance(i, str) and i.strip().isdigit():
                        i = int(i)
                    if not isinstance(r.get("actors"), list):
                        continue
                    if isinstance(i, int) and 0 <= i < len(beats) and r.get("actors"):
                        ok = []
                        for x in r["actors"]:
                            if not isinstance(x, dict):
                                continue
                            xn = str(x.get("name") or "").lower()
                            for n in names:
                                if xn == n.lower() or _short(xn) == _short(n):
                                    x["name"] = n
                                    ok.append(x)
                                    break
                        if ok or not names:
                            r["actors"] = ok or r["actors"]
                            out[i] = {k: r.get(k) for k in ("scene", "time", "framing", "actors", "props", "fx")}
            except Exception as e:  # network, quota, bad JSON: the rules below cover it
                if log:
                    log("traco director fallback (%s)" % str(e)[:120])
    prev = None
    for i, b in enumerate(beats):
        if out[i] is None:
            out[i] = beat_from_text(b.get("scene", ""), characters, None, b.get("say", ""), i, prev)
        if b.get("label"):
            out[i]["label"] = b["label"] if isinstance(b["label"], dict) else {"text": str(b["label"])}
        prev = out[i].get("scene")
    return out
