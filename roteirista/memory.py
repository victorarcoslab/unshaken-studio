"""Memória do Roteirista: guarda tudo o que já foi escrito e mede similaridade.

Sem dependências externas. Similaridade = máximo entre
  - Jaccard de trigramas de palavras (pega frases copiadas) e
  - Jaccard de palavras de conteúdo (pega o "mesmo assunto, mesmas ideias").
"""
from __future__ import annotations
import json, re
from datetime import date, timedelta
from config import MEMORY_FILE, MEMORY_DAYS, RECENT_PATTERN_DAYS

STOP = set("""a an the and or but if then so of to in on at for with by from as is are was were be been
being it its this that these those you your yours i me my we our they them their he she his her not no do does
did have has had will would can could should just than too very more most into out up down over about what
which who whom how why when where all any some each every there here also only own same such own s t don
gonna get got like really""".split())


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9$%']+", text.lower())


def _content(text: str) -> set[str]:
    return {w for w in _words(text) if w not in STOP and len(w) > 2}


def _trigrams(text: str) -> set[tuple]:
    w = _words(text)
    return {tuple(w[i:i + 3]) for i in range(len(w) - 2)}


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def similarity(a: str, b: str) -> float:
    return round(max(_jaccard(_trigrams(a), _trigrams(b)),
                     _jaccard(_content(a), _content(b))), 3)


# ---- fórmula do título: cópia de qualidade/originality.py (mesma regra do Agente de Qualidade) ----
import difflib
PRON = {"he", "she", "they", "him", "her", "them", "his", "their", "i", "me", "my", "we", "our"}
MOLD = {"why", "how", "what", "stop", "never", "always", "secret", "nobody", "everyone",
        "one", "only", "really", "costs", "paid", "lost", "saved", "makes"}


def skeleton(title: str) -> list[str]:
    out = []
    for tok in re.findall(r"[$€]?\d[\d,.]*(?:[kmb%]\b)?|[a-z']+", title or "", re.I):
        low = tok.lower()
        if low in PRON: out.append("P")
        elif low in ("a", "an", "the"): continue
        elif re.match(r"[$€]?\d", tok): out.append("#")
        elif low in STOP or low in MOLD: out.append(low)
        else: out.append("_")
    sk = []
    for x in out:
        if not (x == "_" and sk and sk[-1] == "_"):
            sk.append(x)
    return sk


def skel_sim(a: str, b: str) -> float:
    sa, sb = skeleton(a), skeleton(b)
    if len(sa) < 3 or len(sb) < 3:
        return 0.0
    return round(difflib.SequenceMatcher(None, sa, sb, autojunk=False).ratio(), 3)


def body_of(script: dict) -> str:
    """Texto sem o CTA (é o que o Agente de Qualidade compara)."""
    return " ".join(b["voiceover"] for b in script.get("beats", []) if b.get("section") != "cta") \
        or script.get("full_voiceover", "")


class Memory:
    def __init__(self, path=MEMORY_FILE):
        self.path = path
        self.items: list[dict] = json.loads(path.read_text()) if path.exists() else []

    def window(self, days: int = MEMORY_DAYS, today: str | None = None) -> list[dict]:
        t = date.fromisoformat(today) if today else date.today()
        cut = (t - timedelta(days=days)).isoformat()
        return [m for m in self.items if m["date"] >= cut]

    def most_similar(self, text: str, field: str = "body", today=None, top: int = 3, fn=None):
        fn = fn or similarity
        get = lambda m: m.get(field) or (m.get("full_voiceover") if field == "body" else None)
        scored = [(fn(text, get(m)), m) for m in self.window(today=today) if get(m)]
        scored.sort(key=lambda x: -x[0])
        return [{"score": s, "date": m["date"], "title": m["title"], field: get(m)[:160]}
                for s, m in scored[:top]]

    def recent_patterns(self, today=None) -> dict:
        """Tipos de hook, estruturas e CTAs usados nos últimos dias (para variar)."""
        rec = self.window(RECENT_PATTERN_DAYS, today)
        count = lambda k: {v: sum(1 for m in rec if m.get(k) == v) for v in {m.get(k) for m in rec}}
        return {"hook_type": count("hook_type"), "structure": count("structure"),
                "cta_type": count("cta_type"), "story_type": count("story_type"), "tone": count("tone"),
                "character_names_used": sorted({n for m in rec for n in m.get("characters", [])}),
                "days": RECENT_PATTERN_DAYS}

    def last_n(self, n: int, today=None) -> list[dict]:
        return sorted(self.window(today=today), key=lambda m: (m["date"], int(m["slot"])))[-n:]

    def recent_hooks_and_titles(self, n: int = 60, today=None) -> list[str]:
        return [f'{m["date"]} | {m["title"]} | hook: "{m["hook"]}"' for m in self.window(today=today)[-n:]]

    def add(self, day: str, script: dict):
        self.items.append({
            "date": day, "slot": script["slot"], "title": script["title"],
            "topic_title": script["topic_title"], "hook": script["hook"],
            "hook_type": script["hook_type"], "structure": script["structure"],
            "cta_type": script["cta"]["type"], "full_voiceover": script["full_voiceover"], "body": body_of(script),
            "takeaway": script.get("takeaway", ""), "story_type": script.get("story_type", ""),
            "tone": (script.get("delivery") or {}).get("tone", ""),
            "characters": [c["name"].split(",")[0].strip().lower() for c in script.get("characters", [])],
        })

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.items, indent=1, ensure_ascii=False))
