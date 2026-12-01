"""Adapter for the long-video pipeline (longo/visual.py contract). Copy or import as longo/motor_traco.py:

    # longo/motor_traco.py
    import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
    from traco.motor_traco import *          # NAME, DRAWS_LABELS, prepare, render_still, render_thumb

and set "motor": "traco" in longo/modo.json. Works for Shorts too: pass ctx["size"] = (1080, 1920).
"""
import json
import os

from . import render_still as _still
from .auto import direct, looks_from_cast

NAME = "traco"
DRAWS_LABELS = True
__all__ = ["NAME", "DRAWS_LABELS", "prepare", "render_still", "render_thumb"]


def _all_beats(script):
    if script.get("beats"):
        return script["beats"]
    out = []
    for ch in script.get("chapters", []):
        out.extend(ch.get("beats", []))
    return out


def prepare(ctx):
    """Once per video: fix the cast's looks and plan every still (one LLM call per 30 beats, else rules)."""
    script = ctx["script"]
    beats = _all_beats(script)
    ask = None
    if not os.environ.get("TRACO_NO_LLM"):
        try:
            from llm import ask_json          # longo/llm.py (Gemini free tier)
            ask = lambda system, user: ask_json(system, user, temperature=0.6)
        except Exception:
            ask = None
    genders = {}
    ctx["traco_plan"] = direct(beats, script.get("characters"), ask, log=ctx.get("log"), genders=genders)
    ctx["traco_cast"] = looks_from_cast(script.get("characters"), genders)
    try:
        with open(os.path.join(str(ctx["dir"]), "traco_plan.json"), "w") as f:
            json.dump(ctx["traco_plan"], f, indent=1)
    except Exception:
        pass


def _plan(beat, ctx):
    plan = ctx.get("traco_plan") or []
    i = beat.get("index", 0)
    if 0 <= i < len(plan):
        return plan[i]
    from .auto import beat_from_text
    return beat_from_text(beat.get("scene", ""), ctx["script"].get("characters"), beat.get("label"),
                          beat.get("say", ""), i)


def render_still(beat, ctx, out_path):
    W, H = ctx.get("size", (1920, 1080))
    if "traco_cast" not in ctx:
        prepare(ctx)
    return _still(_plan(beat, ctx), str(out_path), W, H, ctx["traco_cast"], seed=beat.get("index", 0))


def render_thumb(beat, ctx, out_path):
    """Cover base: the protagonist alone, waist up, on the right, looking left. The lower left stays free of
    characters, labels and effects for the cover text (the pipeline writes the title)."""
    W, H = ctx.get("size", (1280, 720))
    if "traco_cast" not in ctx:
        prepare(ctx)
    b = dict(_plan(beat, ctx))
    actors = [dict(a) for a in (b.get("actors") or [])[:1]]
    for a in actors:
        a["x"], a["facing"] = 0.0, "left"
        if a.get("pose") in ("run", "walk", "sit", "type", "carry", "open", "cheer", "shrug", "beg"):
            a["pose"] = "show" if a.get("item") else "think"
    b.update(actors=actors, framing="medium", label=None, props=[], anchor="right",
             fx=[f for f in (b.get("fx") or []) if f in ("shine", "money_rain")])
    return _still(b, str(out_path), W, H, ctx["traco_cast"], seed=beat.get("index", 0))
