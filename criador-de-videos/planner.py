"""Divide a narração em tomadas curtas (2-3 s) e decide, para cada uma, a cena, o movimento de câmera
e a transição. Os pontos de corte saem do código (sempre no começo de uma palavra, de preferência
depois de pontuação); o Claude só escreve o conteúdo de cada tomada. Sem chave, um plano simples assume.
"""
from __future__ import annotations
import itertools
import json
import os
import random
import config as C
from style import STYLE_PROMPT


def cut_points(words: list[dict], beats: list[dict], duration: float) -> list[dict]:
    """Tomadas contíguas cobrindo [0, duration]. Cada tomada pertence a um beat e lista as palavras faladas.

    Corta de preferência no fim de uma frase; se a frase for longa demais, corta no meio dela (sempre no começo
    de uma palavra que não seja "the/a/of..."). O hook (beat 0) corta mais rápido, como nos shorts que retêm.
    """
    from captions import GLUE_NEXT, NUMBER
    n = len(words)

    def phrase_end(i):
        return i + 1 >= n or words[i]["text"][-1:] in ".,!?;:—" or (words[i + 1]["start"] - words[i]["end"]) > 0.2 \
            or words[i + 1].get("beat") != words[i].get("beat")
    next_end = [0.0] * n            # instante do próximo corte "natural" a partir da palavra i
    nxt_t = duration
    for i in range(n - 1, -1, -1):
        if phrase_end(i):
            nxt_t = words[i + 1]["start"] if i + 1 < n else duration
        next_end[i] = nxt_t

    shots, cur_start, cur_words = [], 0.0, []
    for i, w in enumerate(words):
        nxt = words[i + 1] if i + 1 < n else None
        cur_words.append(w)
        if nxt is None:
            break
        hook = w.get("beat", 0) == 0
        target = C.SHOT_TARGET * (0.7 if hook else 1.0)
        smax = C.SHOT_MAX * (0.75 if hook else 1.0)
        el = nxt["start"] - cur_start
        beat_change = nxt.get("beat") != w.get("beat")
        natural = phrase_end(i) and el >= max(C.SHOT_MIN * (0.8 if hook else 1), target * 0.8)
        too_long_ahead = (next_end[i + 1] - cur_start) > smax and el >= target * 0.85 \
            and w["clean"].lower() not in GLUE_NEXT \
            and not (NUMBER.search(w["clean"]) and NUMBER.search(nxt["clean"])) and (next_end[i + 1] - nxt["start"]) >= C.SHOT_MIN * 0.8
        if (beat_change and el >= C.SHOT_MIN * 0.75) or natural or too_long_ahead or el >= smax * 1.25:
            cut = max(cur_start + 0.5, nxt["start"] - 0.04)   # corta um tiquinho antes da palavra, como num editor
            shots.append({"start": cur_start, "end": cut, "words": cur_words})
            cur_start, cur_words = cut, []
    shots.append({"start": cur_start, "end": duration, "words": cur_words})
    # funde uma última tomada curta demais
    if len(shots) > 1 and shots[-1]["end"] - shots[-1]["start"] < C.SHOT_MIN:
        last = shots.pop(); shots[-1]["end"] = last["end"]; shots[-1]["words"] += last["words"]
    for k, s in enumerate(shots):
        s["index"] = k
        s["text"] = " ".join(w["text"] for w in s["words"])
        s["beat"] = s["words"][0].get("beat", 0) if s["words"] else (shots[k - 1]["beat"] if k else 0)
    return shots


# ---------------- plano simples (sem Claude) ----------------
def heuristic_plan(shots: list[dict], beats: list[dict]) -> list[dict]:
    rng = random.Random(42)
    moves = itertools.cycle(C.CAMERA_MOVES)
    for s in shots:
        b = beats[s["beat"]] if s["beat"] < len(beats) else {}
        first_of_beat = s["index"] == 0 or shots[s["index"] - 1]["beat"] != s["beat"]
        s["scene"] = (b.get("visual") or "the main character reacting") + \
            ("" if first_of_beat else f" (different angle/moment, matching the line: \"{s['text']}\")")
        s["camera"] = next(moves)
        s["transition_in"] = "cut" if s["index"] == 0 else (
            rng.choice(["whip_left", "whip_right", "flash"]) if first_of_beat else rng.choice(["cut", "cut", "dissolve", "whip_left"]))
        s["reuse_image_of"] = None
    return shots


# ---------------- plano com Claude ----------------
_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["shots"],
    "properties": {"shots": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["index", "scene", "camera", "transition_in", "reuse_image_of"],
        "properties": {
            "index": {"type": "integer"},
            "scene": {"type": "string"},
            "camera": {"type": "string", "enum": C.CAMERA_MOVES},
            "transition_in": {"type": "string", "enum": C.TRANSITIONS},
            "reuse_image_of": {"type": ["integer", "null"]},
        }}}},
}

_SYSTEM = f"""You are the shot designer for a faceless animated YouTube Shorts / TikTok channel about Stoicism in everyday life.
Visual style of every frame: {STYLE_PROMPT}

You get the narration already split into short shots (each 1.6-3.6 s, with the exact words spoken) plus the
scriptwriter's beat-level visual idea and the recurring characters. For EACH shot write:
- scene: one concrete image to generate (who is in frame, where, doing what, facial emotion, key props, framing
  such as close-up / wide / over-the-shoulder / top-down / cutaway diagram). It must literally illustrate the words
  of that shot, like the reference style where the picture always matches the sentence. Vary framing shot to shot.
  Visual metaphors are great (a storm cloud over one head, a tiny person under a giant phone, two doors labeled by what is and is not up to you). No text or numbers inside the image
  unless essential; never logos, real brands or real people.
- camera: the slow move over the still image. Alternate; push_in for tension/reveals, pull_out for context.
- transition_in: how we enter the shot. Mostly "cut"; use whip_* when the place or time changes, "flash" for a
  reveal or punchline, "dissolve" only for time passing. Shot 0 is always "cut".
- reuse_image_of: index of an EARLIER shot whose image can be reused with a different camera move (same moment,
  continuing sentence), else null. Use it sparingly (max 1 in 5 shots); it saves cost but too much looks static.
Write scenes in English. Return all shots, same count and order as given."""


def claude_plan(shots: list[dict], beats: list[dict], characters: list[dict], title: str) -> list[dict]:
    import anthropic
    client = anthropic.Anthropic()
    payload = {
        "title": title, "characters": characters,
        "beats": [{"index": i, "section": b.get("section"), "visual_idea": b.get("visual", "")} for i, b in enumerate(beats)],
        "shots": [{"index": s["index"], "beat": s["beat"], "seconds": round(s["end"] - s["start"], 2), "words": s["text"]} for s in shots],
    }
    r = client.beta.messages.create(
        model=C.CLAUDE_MODEL, max_tokens=16000, system=_SYSTEM,
        output_config={"effort": C.CLAUDE_EFFORT, "format": {"type": "json_schema", "schema": _SCHEMA}},
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
    )
    if r.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"planner stop_reason={r.stop_reason}")
    text = "".join(b.text for b in r.content if b.type == "text")
    plan = {p["index"]: p for p in json.loads(text)["shots"]}
    if len(plan) != len(shots):
        raise RuntimeError(f"planner returned {len(plan)} shots, expected {len(shots)}")
    for s in shots:
        p = plan[s["index"]]
        s["scene"], s["camera"], s["transition_in"] = p["scene"], p["camera"], p["transition_in"]
        ro = p.get("reuse_image_of")
        s["reuse_image_of"] = ro if isinstance(ro, int) and 0 <= ro < s["index"] else None
    shots[0]["transition_in"] = "cut"
    return shots


def from_file(shots: list[dict], path, title: str = "") -> bool:
    """Usa um plano escrito à mão (ex.: pela sessão agendada do Claude) se ele for desta narração:
    mesmo título, mesma quantidade de tomadas e as mesmas palavras em cada tomada."""
    from pathlib import Path
    p = Path(path)
    if not p.exists():
        return False
    data = json.loads(p.read_text())
    if title and data.get("title") and data["title"] != title:
        print(f"[planner] {p.name}: título '{data['title']}' não é o desta narração; ignorado")
        return False
    words_plan = [x.get("words", "") for x in data.get("shots", [])]
    if len(words_plan) == len(shots) and any(w != s["text"] for w, s in zip(words_plan, shots)):
        print(f"[planner] {p.name}: as falas das tomadas não batem com a narração atual; ignorado")
        return False
    items = {x["index"]: x for x in data.get("shots", []) if x.get("scene") or isinstance(x.get("anim"), dict)}
    if len(items) != len(shots):
        print(f"[planner] {p.name}: {len(items)} cenas para {len(shots)} tomadas; ignorado")
        return False
    for s in shots:
        x = items[s["index"]]
        s["scene"] = x.get("scene") or ""
        s["spec"] = x.get("spec") if isinstance(x.get("spec"), dict) else None
        s["anim"] = x.get("anim") if isinstance(x.get("anim"), dict) else None
        s["camera"] = x.get("camera") if x.get("camera") in C.CAMERA_MOVES else "push_in"
        s["transition_in"] = x.get("transition_in") if x.get("transition_in") in C.TRANSITIONS else "cut"
        ro = x.get("reuse_image_of")
        s["reuse_image_of"] = ro if isinstance(ro, int) and 0 <= ro < s["index"] else None
    shots[0]["transition_in"] = "cut"
    return True


def export(shots: list[dict], beats: list[dict], characters: list[dict], title: str, path) -> None:
    """Escreve o plano para ser preenchido (campo scene etc.) pela sessão agendada, sem API key."""
    from pathlib import Path
    import random as _r
    import os as _os
    if _os.environ.get("VIDEO_ENGINE", "toon") in ("toon", "traco"):
        # motor toon: o desenho (campo `toon` de cada tomada) é escrito depois por nuvem/agent.py plans + toon_engine
        heuristic_plan(shots, beats)
        Path(path).write_text(json.dumps({
            "engine": _os.environ.get("VIDEO_ENGINE", "toon"), "title": title, "characters": characters,
            "beats": [{"index": i, "section": b.get("section"), "visual_idea": b.get("visual", ""),
                       "on_screen_text": b.get("on_screen_text", "")} for i, b in enumerate(beats)],
            "shots": [{"index": s["index"], "beat": s["beat"], "seconds": round(s["end"] - s["start"], 2), "words": s["text"],
                       "scene": "", "transition_in": s["transition_in"]} for s in shots]}, indent=2, ensure_ascii=False))
        return
    if _os.environ.get("VIDEO_ENGINE", "toon") == "anim":
        return export_anim(shots, beats, characters, title, path)
    from visuals.blender_scene import SPEC_DOC, spec_from_text
    heuristic_plan(shots, beats)
    for s in shots:
        s["spec"] = spec_from_text(s["scene"], characters, _r.Random(s["index"]))
    Path(path).write_text(json.dumps({
        "instructions": _SYSTEM + "\n\n" + SPEC_DOC + "\nThe spec is what actually gets rendered: write it carefully for every shot; "
                        "the scene text is the human-readable version. A pre-filled guess is provided; replace it.\n"
                        "ANTI-TEMPLATE RULE (YouTube penalises repetitive, mass-produced content): this video must not look "
                        "like the other videos of the day. Use at least 4 different envs, never the same env 3 shots in a "
                        "row, mix framings (wide/medium/close/top_down/low_angle), vary times of day, poses and props, and "
                        "do not copy shot sequences from other plans. Transitions: mostly cut, but vary which accents you use.", "title": title, "characters": characters,
        "beats": [{"index": i, "section": b.get("section"), "visual_idea": b.get("visual", "")} for i, b in enumerate(beats)],
        "shots": [{"index": s["index"], "beat": s["beat"], "seconds": round(s["end"] - s["start"], 2), "words": s["text"],
                   "scene": "", "spec": s["spec"], "camera": s["camera"], "transition_in": s["transition_in"], "reuse_image_of": None}
                  for s in shots]}, indent=2, ensure_ascii=False))


def plan(words, beats, duration, characters, title, use_claude: bool | None = None,
         plan_file=None) -> tuple[list[dict], str]:
    shots = cut_points(words, beats, duration)
    if plan_file and from_file(shots, plan_file, title):
        return shots, "plan_file"
    if use_claude is None:
        use_claude = bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))
    if use_claude:
        try:
            return claude_plan(shots, beats, characters, title), "claude"
        except Exception as e:  # noqa: BLE001 - qualquer falha cai no plano simples
            print(f"[planner] Claude falhou ({e}); usando plano simples")
    return heuristic_plan(shots, beats), "heuristic"


ANIM_RULES = """You are the shot designer of channel 1, an animated finance/entrepreneurship Shorts channel. The style:
bright flat 2D cartoon worlds, stick-figure characters with big round white heads and very expressive faces, who ACT
the story out (walk, run, chase, count money, celebrate, panic), plus big animated explainer graphics (numbers that
count up, math step by step, bars, comparisons, checklists, stamps). The viewer must understand the idea even with
the sound off. Retention rules: the first shot (0-2 s) must be the most striking image of the video (action + a
number or a stamp), something changes on screen every 1-3 s, every number/price/%/year spoken appears as a graphic at
that moment, and the payoff shot shows the takeaway as a checklist, equation or stamp.
You get the narration already cut into shots (exact words). For EACH shot fill "anim" (what is drawn) and "scene"
(one human-readable line). A rough guess is pre-filled: rewrite it so the picture literally shows the words.
Vary env, framing, camera and poses shot to shot (at least 4 envs per video, never the same env 3 shots in a row).
transition_in: mostly "cut"; whip_left/whip_right/whip_up when place or time changes; "flash" for a reveal; shot 0 is "cut".
"""


def export_anim(shots, beats, characters, title, path) -> None:
    from pathlib import Path
    import sys as _s
    _s.path.insert(0, str(Path(__file__).resolve().parent))
    from anim.shot import SPEC_DOC, auto_anim
    heuristic_plan(shots, beats)
    names = [c.get("name") for c in characters or []]
    Path(path).write_text(json.dumps({
        "instructions": ANIM_RULES + "\n" + SPEC_DOC,
        "title": title, "characters": characters,
        "beats": [{"index": i, "section": b.get("section"), "visual_idea": b.get("visual", ""),
                   "on_screen_text": b.get("on_screen_text", "")} for i, b in enumerate(beats)],
        "shots": [{"index": s["index"], "beat": s["beat"], "seconds": round(s["end"] - s["start"], 2), "words": s["text"],
                   "scene": "", "anim": auto_anim(s, beats, names), "transition_in": s["transition_in"]}
                  for s in shots]}, indent=2, ensure_ascii=False))
