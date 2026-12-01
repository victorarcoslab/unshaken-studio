"""Checagens do Rei do SEO. Nada aqui usa IA: regras das plataformas, honestidade e anti-repetição.

Honestidade (regra nº 1 do the owner: chamativo, mas nunca mentir):
- todo número do título, capa, legendas e descrição tem que aparecer na fala do vídeo ou no roteiro aprovado;
- cada "claim" precisa de uma evidência que exista de verdade na narração;
- frases de clickbait enganoso são proibidas, e palavras fortes ("secret", "never", "always"...) só passam
  se a própria narração usar a ideia.
"""
from __future__ import annotations
import re
from difflib import SequenceMatcher
import config as C

# ---------------- números: dígitos e por extenso ----------------
UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve "
                                     "thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
SCALES = {"hundred": 100, "thousand": 1e3, "k": 1e3, "million": 1e6, "m": 1e6, "mm": 1e6,
          "billion": 1e9, "b": 1e9, "bn": 1e9, "trillion": 1e12, "t": 1e12}


def spoken_numbers(text: str) -> list[float]:
    """'two point six billion' -> 2.6e9, 'thirty-three hundred' -> 3300, 'five' -> 5."""
    toks = re.findall(r"[a-z]+|[^a-z\s]", text.lower().replace("-", " "))
    out: list[float] = []
    cur = total = 0.0
    frac, have, in_frac = "", False, False

    def flush():
        nonlocal cur, total, frac, have, in_frac
        if have:
            out.append(total + cur + (float("0." + frac) if frac else 0.0))
        cur = total = 0.0
        frac, have, in_frac = "", False, False

    for k, t in enumerate(toks):
        if t in ("a", "one") and not have and k + 1 < len(toks) and toks[k + 1] in (
                "hundred", "thousand", "million", "billion", "trillion"):
            cur, have = 1.0, True; continue
        if in_frac and t in UNITS and UNITS[t] < 10:
            frac += str(UNITS[t]); continue
        if t in TENS and have and not in_frac and not total and 1 <= cur <= 19 and toks[k - 1] in UNITS:
            cur = cur * 100 + TENS[t]; continue  # "one fifty" = 150, "nine ninety-nine" = 999
        if t in UNITS or t in TENS:
            if in_frac:
                flush()
            cur += UNITS.get(t, TENS.get(t, 0)); have = True
        elif t == "point" and have and not in_frac:
            in_frac = True
        elif t == "hundred" and have:
            cur = ((cur or 1) + (float("0." + frac) if frac else 0)) * 100; frac, in_frac = "", False
        elif t in ("thousand", "million", "billion", "trillion") and have:
            total += (cur + (float("0." + frac) if frac else 0)) * SCALES[t]
            cur, frac, in_frac = 0.0, "", False
        elif t == "and" and have and not in_frac and toks[k - 1] == "hundred":
            continue  # "one hundred and twenty"; "a million and two billion" são dois números
        else:
            flush()
            if t == "half":
                out.append(0.5)
    flush()
    return out


DIGIT = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(k|m|mm|b|bn|t|thousand|million|billion|trillion)?\b(%)?", re.I)


def digit_numbers(text: str) -> list[float]:
    vals = []
    for m in DIGIT.finditer(text):
        raw, scale, _ = m.groups()
        try:
            v = float(raw.replace(",", ""))
        except ValueError:
            continue
        if scale:
            v *= SCALES[scale.lower()]
        vals.append(v)
    return vals


def all_numbers(text: str) -> list[float]:
    return digit_numbers(text) + spoken_numbers(text)


def _close(a: float, b: float) -> bool:
    return a == b or (max(a, b) > 0 and abs(a - b) / max(a, b) <= 0.01)


def unsupported_numbers(text: str, approved: str) -> list[float]:
    ok = all_numbers(approved)
    return [v for v in digit_numbers(text) + spoken_numbers(text) if not any(_close(v, o) for o in ok)]


# ---------------- clickbait enganoso ----------------
BANNED = [  # nunca, em nenhum campo
    r"guarantee", r"risk[- ]free", r"get rich quick", r"free money", r"overnight millionaire",
    r"you won'?t believe", r"doctors hate", r"they don'?t want you to know", r"banks hate",
    r"100% (?:legit|proven|works)", r"instant(?:ly)? rich", r"never lose", r"can'?t lose",
    r"\bgone wrong\b", r"\bnot clickbait\b", r"\bmust watch\b", r"\(emotional\)", r"\bshocking truth\b",
]
STRONG = {  # só se a narração usar a mesma ideia
    "secret": r"secret|nobody|no one|hidden|quietly|don'?t tell",
    "never": r"never|don'?t ever",
    "always": r"always|every time",
    "millionaire": r"millionaire|million",
    "passive income": r"passive",
    "quit": r"quit",
    "illegal": r"illegal|law",
    "scam": r"scam|trick|fraud",
    "rich": r"rich|wealth|million|billion",
    "free": r"free",
    "everyone": r"everyone|everybody|most people",
    "only": r"only|just",
}
PORTUGUESE = re.compile(r"\b(você|voce|não|nao|dinheiro|como|para|porque|então|vídeo|seu|sua|isso|muito)\b", re.I)


def _words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9$%']+", s.lower())


def evidence_found(evidence: str, approved: str) -> bool:
    """A evidência precisa estar na narração (aceita pontuação diferente e pequenas variações)."""
    ev, ap = " ".join(_words(evidence)), " ".join(_words(approved))
    if len(ev) < 8:
        return False
    if ev in ap:
        return True
    m = SequenceMatcher(None, ap, ev, autojunk=False).find_longest_match(0, len(ap), 0, len(ev))
    return m.size >= 0.85 * len(ev)


# ---- fórmula do título (mesma medida do Agente de Qualidade, qualidade/originality.py) ----
_STOP = set("""a an the and or but if then so of to in on at for with by from as is are was were be been being it its
this that these those you your yours i me my we our they them their he she his her not no do does did have has had
will would can could should just than too very more most into out up down over about what which who whom how why
when where all any some each every there here also only own same such s t don gonna get got like really""".split())
_PRON = {"he", "she", "they", "him", "her", "them", "his", "their", "i", "me", "my", "we", "our"}
_KEEP = {"why", "how", "what", "stop", "never", "always", "secret", "nobody", "everyone", "one", "only", "really",
         "costs", "paid", "lost", "saved", "makes"}


def skeleton(title: str) -> list[str]:
    out = []
    for tok in re.findall(r"[$€]?\d[\d,.]*(?:[kmb%]\b)?|[a-z']+", title or "", re.I):
        low = tok.lower()
        if low in _PRON:
            out.append("P")
        elif low in ("a", "an", "the"):
            continue
        elif re.match(r"[$€]?\d", tok):
            out.append("#")
        elif low in _STOP or low in _KEEP:
            out.append(low)
        else:
            out.append("_")
    sk = []
    for t in out:
        if not (t == "_" and sk and sk[-1] == "_"):
            sk.append(t)
    return sk


def skel_sim(a: str, b: str) -> float:
    sa, sb = skeleton(a), skeleton(b)
    if len(sa) < 3 or len(sb) < 3:
        return 0.0
    return round(SequenceMatcher(None, sa, sb, autojunk=False).ratio(), 3)


def _hashtag_errors(tags: list[str], where: str) -> list[str]:
    errs = []
    for h in tags:
        if h.startswith("#") or not re.fullmatch(r"[a-z0-9_]{2,40}", h):
            errs.append(f"{where}: hashtag '{h}' must be lowercase letters/digits, no '#', no spaces")
    if len(set(tags)) != len(tags):
        errs.append(f"{where}: duplicated hashtags")
    return errs


def check(draft: dict, *, approved: str, transcript: str, disclaimer: str, past: list[dict],
          today_others: list[dict]) -> tuple[list[str], list[str], dict]:
    """Retorna (erros, avisos, métricas). Erros = REJECTED."""
    E, W = [], []
    yt, tt = draft["youtube"], draft["tiktok"]
    title, desc, cap, cover = yt["title"], yt["description"], tt["caption"], tt["cover_text"]
    pk = draft["primary_keyword"].lower().strip()

    # --- limites das plataformas ---
    if not (1 <= len(title) <= C.YT_TITLE_MAX):
        E.append(f"YouTube title has {len(title)} chars (max {C.YT_TITLE_MAX})")
    elif not (C.YT_TITLE_IDEAL[0] <= len(title) <= C.YT_TITLE_IDEAL[1]):
        W.append(f"YouTube title {len(title)} chars, ideal {C.YT_TITLE_IDEAL[0]}-{C.YT_TITLE_IDEAL[1]}")
    if "#" in title:
        E.append("no hashtags inside the YouTube title (they go at the end of the description)")
    if title.isupper() or sum(w.isupper() and len(w) > 3 for w in title.split()) > 2:
        E.append("too many ALL-CAPS words in the title (max 2, reads as spam)")
    if title.count("!") > 1 or "?!" in title:
        E.append("max one '!' in the title")
    if len(desc) > C.YT_DESC_MAX:
        E.append("YouTube description too long")
    first = desc.split("\n")[0]
    if len(first) > 150:
        W.append("description line 1 > 150 chars: it gets cut in search")
    d_tags = re.findall(r"(?<![\w&])#([A-Za-z][A-Za-z0-9_]*)", desc)
    if not (C.YT_DESC_HASHTAGS[0] <= len(d_tags) <= C.YT_DESC_HASHTAGS[1]):
        E.append(f"description needs {C.YT_DESC_HASHTAGS[0]}-{C.YT_DESC_HASHTAGS[1]} hashtags at the end, has {len(d_tags)}")
    if "shorts" not in [t.lower() for t in d_tags]:
        W.append("add #shorts in the description")
    tags_chars = sum(len(t) for t in yt["tags"]) + 2 * max(0, len(yt["tags"]) - 1)
    if tags_chars > C.YT_TAGS_CHARS_MAX:
        E.append(f"YouTube tags total {tags_chars} chars (max {C.YT_TAGS_CHARS_MAX})")
    if not (C.YT_TAGS_COUNT[0] <= len(yt["tags"]) <= C.YT_TAGS_COUNT[1]):
        E.append(f"YouTube tags: {len(yt['tags'])}, need {C.YT_TAGS_COUNT[0]}-{C.YT_TAGS_COUNT[1]}")
    if any("#" in t for t in yt["tags"]):
        E.append("YouTube tags must not contain '#'")
    full_tt = cap + "\n" + " ".join("#" + h for h in tt["hashtags"])
    if len(full_tt) > C.TT_CAPTION_MAX:
        E.append("TikTok caption + hashtags over 2200 chars")
    elif len(cap) > C.TT_CAPTION_IDEAL_MAX:
        W.append(f"TikTok caption {len(cap)} chars, keep it under {C.TT_CAPTION_IDEAL_MAX}")
    if re.search(r"(?<![\w&])#[A-Za-z]", cap):
        E.append("TikTok hashtags go in tiktok.hashtags, not inside the caption")
    if not (C.TT_HASHTAGS[0] <= len(tt["hashtags"]) <= C.TT_HASHTAGS[1]):
        E.append(f"TikTok hashtags: {len(tt['hashtags'])}, need {C.TT_HASHTAGS[0]}-{C.TT_HASHTAGS[1]}")
    E += _hashtag_errors(tt["hashtags"], "tiktok")
    E += _hashtag_errors([t.lower() for t in d_tags], "youtube description")
    if len(cover.split()) > C.COVER_TEXT_MAX_WORDS:
        E.append(f"cover_text has {len(cover.split())} words (max {C.COVER_TEXT_MAX_WORDS})")
    if not (C.TITLE_VARIANTS[0] <= len(draft["title_variants"]) <= C.TITLE_VARIANTS[1]):
        E.append(f"title_variants: need {C.TITLE_VARIANTS[0]}-{C.TITLE_VARIANTS[1]}")

    # --- marca ---
    if C.BRAND_TAG not in [t.lower() for t in yt["tags"]]:
        E.append(f"YouTube tags must include the channel name '{C.BRAND_TAG}'")
    if C.CHANNEL_NAME.lower() not in desc.lower():
        E.append(f"YouTube description must include the brand line: {C.BRAND_LINE}")

    # --- palavra-chave (SEO) ---
    def has_kw(s):
        return pk in s.lower() or all(w in s.lower() for w in pk.split())
    if not pk:
        E.append("primary_keyword is empty")
    else:
        if not has_kw(title):
            W.append("primary keyword not in the YouTube title (ok only if the title is much stronger without it)")
        if not has_kw(first[: C.KEYWORD_FIRST_CHARS + 60]):
            E.append("primary keyword must appear in the first line of the YouTube description")
        if not has_kw(cap.split("\n")[0]):
            E.append("primary keyword must appear in the first line of the TikTok caption (TikTok search)")
        if not any(has_kw(t) for t in yt["tags"]):
            E.append("primary keyword must be one of the YouTube tags")
        if not any(w in transcript.lower() for w in pk.split() if len(w) > 3):
            W.append("primary keyword is never said in the narration: is it really what the video is about?")

    # --- inglês ---
    for name, s in [("title", title), ("description", desc), ("caption", cap), ("cover", cover)]:
        if PORTUGUESE.search(s):
            E.append(f"{name} must be 100% English")

    # --- honestidade ---
    public = {"YouTube title": title, "YouTube description": desc, "TikTok caption": cap, "cover_text": cover}
    for i, v in enumerate(draft["title_variants"]):
        public[f"title_variants[{i}]"] = v
    for name, s in public.items():
        if disclaimer:  # o aviso legal pode dizer "not guaranteed": não conta como clickbait
            s = s.replace(disclaimer, " ")
        for pat in BANNED:
            if re.search(pat, s, re.I):
                E.append(f"{name}: misleading clickbait phrase /{pat}/ is not allowed")
        for word, need in STRONG.items():
            if re.search(rf"\b{word}\b", s, re.I) and not re.search(need, approved, re.I):
                E.append(f"{name}: says '{word}' but the narration never backs that up")
        bad = unsupported_numbers(s, approved)
        if bad:
            E.append(f"{name}: number(s) {', '.join(f'{b:g}' for b in bad)} not in the narration/script")
    # --- data: o vídeo é postado dias depois de ser feito (regra "3 dias à frente") ---
    for name, s in public.items():
        for w in re.findall(r"\b(today|tonight|yesterday|this morning|right now|this week|breaking|just announced)\b", s, re.I):
            if not re.search(rf"\b{w}\b", transcript, re.I):
                E.append(f"{name}: '{w}' ties the post to a day; it is published days after it is written (use evergreen wording)")
    if not draft["claims"]:
        E.append("claims is empty: list every promise of the title/cover with its evidence")
    for c in draft["claims"]:
        if not evidence_found(c["evidence"], approved):
            E.append(f"claim '{c['claim']}': evidence not found in the narration: \"{c['evidence'][:80]}\"")
    if disclaimer:
        key = disclaimer.split(".")[0].lower()
        if key not in desc.lower():
            E.append(f"YouTube description must include the disclaimer: {disclaimer}")
        if key not in cap.lower():
            E.append(f"TikTok caption must include the disclaimer: {disclaimer}")

    # --- nunca repetir ---
    sims = []
    for p in past + today_others:
        for mine, theirs, label in [(title, p.get("yt_title", ""), "title"), (cover, p.get("cover_text", ""), "cover")]:
            if not theirs:
                continue
            r = SequenceMatcher(None, mine.lower(), theirs.lower()).ratio()
            sims.append(r)
            if r >= C.TITLE_SIMILARITY_REJECT:
                E.append(f"{label} too similar ({r:.2f}) to {p['date']} slot {p['slot']}: \"{theirs}\"")
    from datetime import date as _d, timedelta as _td
    cut = ""
    try:
        cut = (_d.fromisoformat(draft.get("_date", "")) - _td(days=C.SKELETON_DAYS)).isoformat()
    except ValueError:
        pass
    for p in past + today_others:
        if p.get("date", "") < cut or not p.get("yt_title"):
            continue
        r = skel_sim(title, p["yt_title"])
        if r >= C.SKELETON_REJECT:
            E.append(f"title uses the same formula ({r:.2f}) as {p['date']} slot {p['slot']}: \"{p['yt_title']}\" "
                     "(YouTube flags mass-produced titles; change the structure, not just numbers/subject)")
    for p in today_others:
        if p.get("primary_keyword", "").lower() == pk:
            W.append(f"same primary keyword as today's slot {p['slot']}: pick a different search phrase")
    metrics = {"yt_title_chars": len(title), "tiktok_caption_chars": len(cap), "yt_tags_chars": tags_chars,
               "max_title_similarity": round(max(sims), 2) if sims else 0.0}
    return E, W, metrics
