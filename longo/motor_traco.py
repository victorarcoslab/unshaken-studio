"""Motor visual "traco" (ilustrações paradas de bonecos, desenho vetorial em CPU) para o vídeo longo.
Usa o mesmo pacote dos Shorts, em criador-de-videos/traco. Se o plano de um beat vindo do Gemini não for desenhável
(visto em 2026-12-01: TypeError unhashable type 'dict'), o beat é redesenhado pelas regras de palavras-chave."""
import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "criador-de-videos"))
from traco import motor_traco as _mt
from traco.auto import beat_from_text as _rules

NAME, DRAWS_LABELS, prepare = _mt.NAME, _mt.DRAWS_LABELS, _mt.prepare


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
