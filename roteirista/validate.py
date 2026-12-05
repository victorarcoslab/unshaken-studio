"""Validação de roteiros sem IA: contagem de palavras, duração e anti-repetição."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))
import retencao  # noqa: E402
import config as C
from schema import ScriptDraft
import re
from memory import Memory, body_of, skel_sim, skeleton, _words


def word_count(text: str) -> int:
    return len([w for w in text.replace("—", " ").split() if any(c.isalnum() for c in w)])


def assemble(draft: ScriptDraft, slot: int, topic_title: str) -> dict:
    full = " ".join(b.voiceover.strip() for b in draft.beats)
    wc = word_count(full)
    return {**draft.model_dump(), "slot": slot, "topic_title": topic_title, "full_voiceover": full,
            "word_count": wc, "est_duration_sec": round(wc / C.WORDS_PER_SEC, 1)}


def check(script: dict, memory: Memory, day: str, today_done: list[dict]) -> list[str]:
    """Devolve a lista de problemas; vazia = aprovado."""
    errs = []
    wc = script["word_count"]
    if wc < C.WORDS_MIN:
        errs.append(f"Too short: {wc} words (~{script['est_duration_sec']} s). Need at least {C.WORDS_MIN} words "
                    f"so the video is never under {C.MIN_SEC} s. Add substance (example, number, second insight), not filler.")
    if wc > C.WORDS_MAX:
        errs.append(f"Too long: {wc} words (~{script['est_duration_sec']} s). Max {C.WORDS_MAX} words to stay under {C.MAX_SEC} s.")
    if not script["beats"] or script["beats"][0]["section"] != "hook":
        errs.append("Beat 1 must be the hook.")
    if word_count(script["hook"]) > 18:
        errs.append("Hook is too long; the opening line should land in 1-3 seconds (ideally under 12 words).")
    if not 5 <= len(script["hashtags"]) <= 8:
        errs.append("Use 5-8 hashtags.")
    script["hashtags"] = [h.lstrip("#").lower() for h in script["hashtags"]]

    full_sim = memory.most_similar(body_of(script), today=day, top=1)
    hook_sim = memory.most_similar(script["hook"], field="hook", today=day, top=1)
    script["similarity_max"] = max([full_sim[0]["score"] if full_sim else 0.0, hook_sim[0]["score"] if hook_sim else 0.0])
    if full_sim and full_sim[0]["score"] >= C.SIMILARITY_REJECT:
        script["similar_to"] = f'{full_sim[0]["date"]} "{full_sim[0]["title"]}"'
        errs.append(f'Too similar ({full_sim[0]["score"]}) to past script {script["similar_to"]}. Change the entry point, structure and examples.')
    if hook_sim and hook_sim[0]["score"] >= C.HOOK_SIMILARITY_REJECT:
        errs.append(f'Hook too close ({hook_sim[0]["score"]}) to a past hook: "{hook_sim[0]["hook"]}". Write a different opening move.')
    if len(script.get("takeaway", "").split()) < 6:
        errs.append("Write the takeaway: one specific, useful sentence the viewer learns.")
    else:
        tk = memory.most_similar(script["takeaway"], field="takeaway", today=day, top=1)
        if tk and tk[0]["score"] >= C.SIMILARITY_REJECT:
            errs.append(f'Takeaway too close ({tk[0]["score"]}) to a past one: "{tk[0]["takeaway"]}". Teach something new.')
    if not any(b.get("emotion") for b in script["beats"]):
        errs.append("Give each beat an emotion for the narrator, and set delivery (tone, pace, note).")
    used = {n for m in memory.window(C.RECENT_PATTERN_DAYS * 2, day) for n in m.get("characters", [])}
    for c in script.get("characters", []):
        n = c["name"].split(",")[0].strip().lower()
        if n in used:
            errs.append(f'Character name "{n}" was used in the last {C.RECENT_PATTERN_DAYS * 2} days. Create a new character.')
    tones = [s.get("delivery", {}).get("tone") for s in today_done]
    if tones.count(script.get("delivery", {}).get("tone")) >= 1:
        errs.append(f'Tone "{script["delivery"]["tone"]}" already used today. Pick a different delivery tone.')
    # --- mesmas regras do Agente de Qualidade (qualidade/originality.py) ---
    ts = memory.most_similar(script["title"], field="title", today=day, top=1, fn=skel_sim)
    if ts and ts[0]["score"] >= C.TITLE_SKEL_REJECT:
        errs.append(f'Title uses the same formula ("{" ".join(skeleton(script["title"]))}", {ts[0]["score"]}) as '
                    f'"{ts[0]["title"]}" ({ts[0]["date"]}). Write a title with a different shape, not just new numbers.')
    pair = (script["hook_type"], script["structure"])
    last = memory.last_n(C.PAIR_LAST_N, today=day)
    if sum(1 for m in last if (m.get("hook_type"), m.get("structure")) == pair) >= C.PAIR_MAX - 1:
        errs.append(f'"{pair[0]} + {pair[1]}" was used too often in the last {C.PAIR_LAST_N} videos. Pick another combination.')
    sents = [x.strip() for x in re.split(r"(?<=[.!?])\s+", body_of(script)) if len(_words(x)) >= 6]
    past_bodies = [" ".join(_words(m.get("body") or m.get("full_voiceover", ""))) for m in memory.window(today=day)]
    boiler = [x for x in sents if sum(1 for b in past_bodies if " ".join(_words(x)) in b) >= 1]
    if boiler:
        errs.append(f"Sentences copied from past scripts: {boiler[:3]}. Rewrite them in new words.")
    for s in today_done:
        if s["hook_type"] == script["hook_type"]:
            errs.append(f'hook_type "{script["hook_type"]}" already used today (slot {s["slot"]}). Pick another.')
        if s["structure"] == script["structure"]:
            errs.append(f'structure "{script["structure"]}" already used today (slot {s["slot"]}). Pick another.')
    errs += retencao.check_beats(script.get("beats") or [])   # método de retenção (2026-12-05)
    return errs
