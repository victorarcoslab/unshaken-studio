"""Converte o alinhamento por caractere da ElevenLabs em palavras, beats e blocos de legenda.

Sem rede e sem LLM: testável offline.
"""
from __future__ import annotations
import re
import config as C

PUNCT_BREAK = re.compile(r"[.,!?;:—–]$|\.\.\.$")
_CLEAN = re.compile(r"^[^\w$%€£]+|[^\w%]+$")


def clean_word(w: str) -> str:
    return _CLEAN.sub("", w.replace("’", "'"))


def strip_tags(al: dict) -> tuple[list, list, list]:
    """Remove as tags de emoção do v3 ("[tense] ") do alinhamento, para não virarem palavras."""
    chars, st, en, depth = [], [], [], 0
    for ch, a, b in zip(al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]):
        if ch == "[":
            depth += 1; continue
        if ch == "]" and depth:
            depth -= 1; continue
        if depth:
            continue
        chars.append(ch); st.append(a); en.append(b)
    return chars, st, en


def chars_to_words(al: dict) -> list[dict]:
    chars, st, en = strip_tags(al)
    words, cur, s, e = [], "", None, None
    for ch, a, b in zip(chars, st, en):
        if ch.isspace():
            if cur:
                words.append({"text": cur, "start": s, "end": e}); cur = ""
            continue
        if not cur:
            s = a
        cur += ch; e = b
    if cur:
        words.append({"text": cur, "start": s, "end": e})
    # descarta tokens só de pontuação (ex.: "—" solto), grudando no anterior
    out = []
    for w in words:
        if not any(c.isalnum() for c in w["text"]) and out:
            out[-1]["text"] += w["text"]; out[-1]["end"] = w["end"]
        else:
            out.append(w)
    for i, w in enumerate(out):
        w["i"] = i; w["clean"] = clean_word(w["text"])
        w["start"] = round(w["start"], 3); w["end"] = round(w["end"], 3)
    return out


def _tokens(text: str) -> list[str]:
    return [t for t in text.split() if any(c.isalnum() for c in t)]


def assign_beats(words: list[dict], beats: list[dict]) -> tuple[list[dict], list[str]]:
    """Marca cada palavra com o beat de origem e devolve os tempos de cada beat."""
    notes = []
    counts = [len(_tokens(b["voiceover"])) for b in beats]
    if sum(counts) != len(words):
        notes.append(f"Contagem de palavras do roteiro ({sum(counts)}) difere do áudio ({len(words)}); beats distribuídos por proporção.")
        total = sum(counts) or 1
        counts = [round(c * len(words) / total) for c in counts]
        counts[-1] = len(words) - sum(counts[:-1])
    idx = 0; timings = []
    for bi, (b, n) in enumerate(zip(beats, counts)):
        seg = words[idx: idx + max(n, 0)]
        for w in seg:
            w["beat"] = bi
        if seg:
            timings.append({"index": bi, "section": b["section"], "start": seg[0]["start"], "end": seg[-1]["end"],
                            "voiceover": b["voiceover"], "on_screen_text": b.get("on_screen_text", ""),
                            "visual": b.get("visual", "")})
        idx += max(n, 0)
    for w in words:
        w.setdefault("beat", len(beats) - 1)
    # beats encostam um no outro: cada um vai até o início do próximo (sem buraco para o vídeo)
    for a, b in zip(timings, timings[1:]):
        a["end"] = b["start"]
    return words, timings


NUMBER_WORDS = set("""zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen
sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million
billion trillion percent dollars dollar bucks k""".split())
# palavras que soam estranhas sozinhas no fim de uma legenda ("on", "the"...): passam para o próximo bloco
WEAK_END = set("a an the and or but of on in to for with at by from your my his her their its is are was so if as that this".split())


def _is_num(w: dict) -> bool:
    c = w["clean"].lower().replace("-", " ").split()
    return any(ch.isdigit() for ch in w["clean"]) or "$" in w["text"] or (bool(c) and all(x in NUMBER_WORDS for x in c))


def caption_chunks(words: list[dict], beats: list[dict]) -> list[dict]:
    """Blocos curtos que seguem o ritmo da fala: quebram em pontuação, pausa e troca de beat,
    não separam números falados ("three hundred dollars") e não terminam em palavra fraca."""
    emph_by_beat = {}
    for bi, b in enumerate(beats):
        emph_by_beat[bi] = {clean_word(t).lower() for t in b.get("on_screen_text", "").split() if len(clean_word(t)) > 3}
    chunks, cur = [], []

    def emit(ws):
        chunks.append({"text": " ".join(w["clean"] for w in ws), "start": ws[0]["start"], "end": ws[-1]["end"],
                       "word_ids": [w["i"] for w in ws],
                       "emphasis": [w["i"] for w in ws if _is_num(w) and w["clean"].lower() not in ("one", "a")
                                    or w["clean"].lower() in emph_by_beat.get(w["beat"], set())]})

    def flush(hard: bool):
        nonlocal cur
        if not cur:
            return
        carry = []
        if not hard:
            while len(cur) > 1 and cur[-1]["clean"].lower() in WEAK_END:
                carry.insert(0, cur.pop())
        emit(cur)
        cur = carry

    for w in words:
        if cur:
            in_number = _is_num(w) and _is_num(cur[-1])
            limit = C.CHUNK_MAX_WORDS + (2 if in_number else 0)
            if w["beat"] != cur[-1]["beat"] or w["start"] - cur[-1]["end"] > C.CHUNK_BREAK_GAP_SEC:
                flush(hard=True)
            elif len(cur) >= limit or (w["end"] - cur[0]["start"] > C.CHUNK_MAX_SEC and not in_number):
                flush(hard=False)
        cur.append(w)
        if PUNCT_BREAK.search(w["text"]):
            flush(hard=True)
    flush(hard=True)
    # cada bloco fica na tela até o próximo começar (no máx. +0.4 s), sem piscar
    for a, b in zip(chunks, chunks[1:]):
        a["end"] = round(min(b["start"], a["end"] + 0.4), 3)
    return chunks
