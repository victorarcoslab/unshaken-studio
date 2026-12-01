"""Motor visual "traco" (ilustrações paradas de bonecos, desenho vetorial em CPU) para o vídeo longo.
Usa o mesmo pacote dos Shorts, em criador-de-videos/traco. Se o plano de um beat vindo do Gemini não for desenhável
(visto em 2026-12-01: TypeError unhashable type 'dict'), o beat é redesenhado pelas regras de palavras-chave."""
import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "criador-de-videos"))
from traco import motor_traco as _mt
from traco.auto import beat_from_text as _rules

NAME, DRAWS_LABELS = _mt.NAME, _mt.DRAWS_LABELS


def _flat(v):
    """Gemini às vezes devolve {"type": "idea"} onde o desenhista espera "idea"."""
    if isinstance(v, dict):
        for k in ("type", "name", "value", "id"):
            if isinstance(v.get(k), str):
                return v[k]
        return next((x for x in v.values() if isinstance(x, str)), None)
    return v


def _clean(b):
    if not isinstance(b, dict):
        return b
    for k in ("scene", "time", "framing"):
        b[k] = _flat(b.get(k))
    fx = b.get("fx") or []
    b["fx"] = [f for f in (_flat(x) for x in (fx if isinstance(fx, list) else [fx])) if isinstance(f, str)]
    pr = b.get("props") or []
    b["props"] = [x if isinstance(x, dict) and isinstance(x.get("type"), str) else {"type": _flat(x)}
                  for x in (pr if isinstance(pr, list) else [pr]) if _flat(x)]
    for a in b.get("actors") or []:
        if isinstance(a, dict):
            for k in ("pose", "expr", "item", "facing"):
                if k in a:
                    a[k] = _flat(a[k])
    return b


def prepare(ctx):
    _mt.prepare(ctx)
    ctx["traco_plan"] = [_clean(b) for b in (ctx.get("traco_plan") or [])]


def _safe(fn, beat, ctx, out_path):
    try:
        return fn(beat, ctx, out_path)
    except Exception as e:                      # plano ruim: troca só este beat pelo das regras e tenta de novo
        i = beat.get("index", 0)
        plan = ctx.get("traco_plan")
        fixed = _rules(beat.get("scene", ""), ctx["script"].get("characters"), beat.get("label"), beat.get("say", ""), i)
        if isinstance(plan, list) and 0 <= i < len(plan):
            plan[i] = fixed
        print(f"[traco] beat {i}: plano do Gemini não desenhável ({type(e).__name__}: {str(e)[:80]}); usando regras", flush=True)
        return fn(beat, ctx, out_path)


def render_still(beat, ctx, out_path):
    return _safe(_mt.render_still, beat, ctx, out_path)


def render_thumb(beat, ctx, out_path):
    return _safe(_mt.render_thumb, beat, ctx, out_path)
