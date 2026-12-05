"""Método de retenção do time (Victor 2026-12-05, checklist de Mario Joos), um arquivo só para todos os agentes.

O texto entra nos prompts do Roteirista (Shorts e longo), do QA e do Revisor Geral; `check_beats` é a parte
que dá para medir sem IA (repetição entre beats, emoção parada, beat que não anda). Não muda nenhuma regra
fixa do canal: duração, tema nunca repetido, final no payoff e rodízio de estilo continuam valendo.
"""
from __future__ import annotations
import re

WRITER = """
## Retention method (owner, 2026-12-05). Check every script on three levels before you answer
1. MECHANICAL: the video has one premise and a proven structure for its kind. For every beat you can say in
   five words why it is there. If the viewer could ask "why am I seeing this?", cut or rewrite the beat.
2. EXPERIENTIAL: every 5-10 second block gives the viewer something NEW: either practical value (a number, a
   step, a mechanism they did not know) or emotional value (tension, relief, surprise, a laugh). Two blocks that
   give the same thing are a waste: no two beats may make the same point, even in different words (implied
   repetition), and no beat may leave the story where it was before (non-progressive beat).
3. NARRATIVE: each beat is caused by the one before it and changes what comes next (use "so" and "but", never
   "and then"). The stakes grow, and the main character or the viewer's understanding is different at the end.
Also:
- Emotion moves: neighbouring beats carry different `emotion` tags, and the script travels through at least
  three different feelings. The same feeling for three beats in a row is flat.
- Visual variety: each beat's visual changes place, action or framing from the beat before it.
- Wide appeal: assume a viewer from any country, age or job. No reference that needs outside knowledge (a
  sports star, a local brand, a meme, jargon) unless the same sentence explains it. Nothing unrelated to the premise.
- Two kinds of enjoyment: the ride is pleasant moment by moment (rhythm, images, surprise) AND the viewer leaves
  with something that matters to their own life. Deliver both, never one in place of the other.
- Peak-end rule: viewers remember the strongest moment and the last one. Plan ONE clear peak (the biggest
  reversal or number) in the second half, and make the final line the most satisfying sentence of the script.
  The standing rule stays: end on the payoff, no recap, no spoken call to action.
List in `retention_devices` where the peak is and what each re-hook opens.
"""

REVIEWER = """

## Retention method (owner, 2026-12-05). Judge it inside "value"
Read the narration line by line (shot by shot) as a viewer who can swipe away at any second. Fail "value" when you
can point to at least one of these, and quote the lines in the notes (they are the rewrite order). "Beat" = one
line or shot of the narration:
- implied repetition: two beats make the same point, even in different words;
- a non-progressive beat: after it the story or the explanation is exactly where it was before;
- a beat with no clear reason to be there, or scenes that do not follow from each other (random moments);
- a 5-10 second stretch that gives neither something to learn nor something to feel;
- a reference most viewers worldwide would not understand, or a detail unrelated to the premise;
- flat emotion: the same feeling from start to finish, with no peak in the second half;
- a weak ending: the last line is not the most satisfying one, or the video fades out after its best moment.
Do not fail for taste. A script with none of these passes, however simple it is.
"""

LONG_OUTLINE = """Retention method (three levels). Mechanical: one premise, and every chapter has a clear reason
to exist. Experiential: each chapter gives something the chapters before it did not (a new fact, a new feeling).
Narrative: each chapter is caused by the previous one, the stakes grow, and the protagonist changes. Plan ONE
peak (the biggest reversal) in the last third and the most satisfying moment at the very end (peak-end rule).
No reference that a viewer from another country would not understand, and nothing unrelated to the premise."""

LONG_BEATS = """Retention: every beat gives something new to learn or to feel. Never make the same point twice,
even in other words, and never write a beat that leaves the story where it was. Each beat follows from the one
before ("so", "but"), and the feeling changes at least every three beats (tension, relief, surprise, warmth)."""

LONG_EDIT = """You are the retention editor of a YouTube channel. Read the narration line by line as a viewer who
can leave at any second. Find ONLY lines with one of these problems:
"repeat": the line makes a point an earlier line already made, even in different words (give the earlier id);
"static": after the line the story is exactly where it was before it;
"offtopic": a reference a viewer from another country would not understand, or unrelated to the premise.
Rewrite each such line so it adds something new and specific that fits the story (a concrete detail, a consequence,
a feeling, the next step), keeping every figure, name and fact consistent with the rest, in 16 to 26 words.
Do not touch good lines. At most 12 fixes.
Answer JSON: {"fixes": [{"id": "chapter.beat", "problem": "repeat|static|offtopic", "say": "new line"}]} (empty list if all good)"""

LEARNING = {
    "date": "2026-12-05",
    "source": "owner (Mario Joos retention checklist)",
    "rule": "Three levels on every video: mechanical (every beat has a reason), experiential (every 5-10 s gives "
            "new practical or emotional value, no two beats alike), narrative (each beat builds on the last). "
            "Emotion varies, no implied repetition, no non-progressive beat, wide appeal, one peak in the second "
            "half and the strongest line last (peak-end rule).",
}

_STOP = set("""a an the and or but so if then than that this these those it its is are was were be been being am
to of in on at for with from by as into out up down over under about after before again not no nor only just very
he she they them his her their him you your we our i me my who what which when where why how do does did done
have has had having will would can could should may might must there here s t one""".split())


def _content(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9']+", str(text).lower()) if w not in _STOP and len(w) > 2}


def _emo(tag: str) -> str:
    return re.split(r"[,;/]", str(tag).lower())[0].strip()


def check_beats(beats: list[dict], say: str = "voiceover") -> list[str]:
    """Problemas de retenção que dá para medir no texto. Lista vazia = passou."""
    errs: list[str] = []
    words = [_content(b.get(say, "")) for b in beats]
    for i in range(len(beats)):
        for j in range(i + 1, len(beats)):
            a, b = words[i], words[j]
            if i == 0 and j == len(beats) - 1:
                continue                                 # a última fala volta ao gancho de propósito (loop)
            if len(a) >= 5 and len(b) >= 5 and len(a & b) / len(a | b) >= 0.6:
                errs.append(f"Retention: beats {i + 1} and {j + 1} say almost the same thing. Every beat must add something "
                            "new (a number, a step, a turn or a feeling); rewrite one of them.")
    emos = [_emo(b.get("emotion", "")) for b in beats]
    if len(beats) >= 5 and all(emos):
        run = 1
        for i in range(1, len(emos)):
            run = run + 1 if emos[i] == emos[i - 1] else 1
            if run == 3:
                errs.append(f'Retention: the emotion "{emos[i]}" is the same for three beats in a row (beats {i - 1} to {i + 1}). '
                            "Neighbouring beats need different feelings.")
                break
        if len(set(emos)) < 3:
            errs.append(f"Retention: only {len(set(emos))} different emotions in the whole script. Travel through at "
                        "least three (for example tense, relieved, surprised).")
    vis = [_content(b.get("visual", "")) for b in beats]
    for i in range(1, len(beats)):
        a, b = vis[i - 1], vis[i]
        if len(a) >= 5 and len(b) >= 5 and len(a & b) / len(a | b) >= 0.8:
            errs.append(f"Retention: beats {i} and {i + 1} show almost the same picture. Change the place, the action or the framing.")
    return errs[:4]
