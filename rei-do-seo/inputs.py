"""Junta tudo o que o Rei do SEO precisa saber sobre um vídeo, vindo dos outros agentes."""
from __future__ import annotations
import json, re
from pathlib import Path
import config as C


def _load(p: Path):
    try:
        return json.loads(p.read_text())
    except Exception:  # noqa: BLE001
        return None


def script_for(day: str, slot: int) -> dict | None:
    d = _load(C.SCRIPTS_DIR / f"{day}.json") or {}
    return next((s for s in d.get("scripts", []) if s["slot"] == slot), None)


def scripts_of(day: str) -> list[dict]:
    return (_load(C.SCRIPTS_DIR / f"{day}.json") or {}).get("scripts", [])


def topic_for(day: str, slot: int) -> dict | None:
    d = _load(C.HANDOFF_DIR / f"{day}.json") or {}
    return next((t for t in d.get("topics", []) if t["slot"] == slot), None)


def top_hashtags(day: str) -> list[dict]:
    return (_load(C.HANDOFF_DIR / f"{day}.json") or {}).get("top_hashtags", [])


def narration_for(day: str, slot: int) -> dict | None:
    d = _load(C.AUDIO_DIR / day / "manifest.json") or {}
    return next((i for i in d.get("items", []) if i.get("slot") == slot), None)


def video_for(day: str, slot: int) -> dict | None:
    d = _load(C.VIDEOS_DIR / day / "manifest.json") or {}
    return next((i for i in d.get("items", []) if i.get("slot") == slot), None)


def shots_for(day: str, slot: int) -> list[dict]:
    """Lista de tomadas do vídeo pronto (slot-N.json) ou do plano (slot-N.plan.json)."""
    v = _load(C.VIDEOS_DIR / day / f"slot-{slot}.json")
    if v and v.get("shot_list"):
        return v["shot_list"]
    p = _load(C.VIDEOS_DIR / day / f"slot-{slot}.plan.json") or {}
    return p.get("shots", [])


def transcript(day: str, slot: int) -> tuple[str, str]:
    """Texto falado de verdade (Narrador) ou, se não houver, o do roteiro. Retorna (texto, fonte)."""
    n = narration_for(day, slot)
    if n and n.get("words"):
        return " ".join(w["text"] for w in n["words"]), "narration"
    s = script_for(day, slot)
    if s:
        return s.get("full_voiceover") or " ".join(b["voiceover"] for b in s["beats"]), "script"
    return "", "none"


def narration_mismatch(day: str, slot: int) -> str:
    """Se o áudio/vídeo não é o roteiro de hoje (ex.: teste do Narrador), devolve o motivo; senão ''."""
    from difflib import SequenceMatcher
    n, s = narration_for(day, slot), script_for(day, slot)
    if not (n and n.get("words") and s):
        return ""
    heard = " ".join(w["text"] for w in n["words"]).lower()[:400]
    written = (s.get("full_voiceover") or "").lower()[:400]
    r = SequenceMatcher(None, heard, written, autojunk=False).ratio()
    if r < 0.6:
        return (f"the narration of slot {slot} (\"{n.get('title')}\") does not match today's script "
                f"(\"{s.get('title')}\"), similarity {r:.2f}")
    return ""


def approved_text(day: str, slot: int) -> str:
    """Tudo que já foi aprovado como fato sobre o vídeo: fala + título/legenda/textos na tela do roteiro.
    Se a narração não bate com o roteiro, só vale o que o vídeo realmente fala."""
    t, _ = transcript(day, slot)
    if narration_mismatch(day, slot):
        return t
    s = script_for(day, slot) or {}
    extra = [s.get("title", ""), s.get("caption", ""), s.get("hook", "")]
    extra += [b.get("on_screen_text", "") for b in s.get("beats", [])]
    return " \n".join([t] + [e for e in extra if e])


def _latest_snapshots(n: int = 3) -> list[dict]:
    files = sorted(C.SNAPSHOT_DIR.glob("*.json"))[-n:]
    return [x for x in (_load(f) for f in files) if x]


WORD = re.compile(r"[a-z0-9$%]+")
STOP = set("the a an and or of to in on for with is are was it its this that you your my i he she they we "
           "how why what who when just get got be by at from as not no yes do does did shorts short".split())


def keywords(text: str) -> set[str]:
    return {w for w in WORD.findall(text.lower()) if w not in STOP and len(w) > 2}


def competitor_titles(day: str, slot: int, k: int = C.COMPETITOR_TITLES) -> list[dict]:
    """Títulos de vídeos em alta coletados pelo Caçador, mais parecidos com o tema deste vídeo."""
    s = script_for(day, slot) or {}
    t = topic_for(day, slot) or {}
    ref = keywords(" ".join([s.get("title", ""), s.get("caption", ""), t.get("working_title", ""),
                             t.get("summary", ""), " ".join(t.get("hashtags", []) + s.get("hashtags", []))]))
    seen, out = set(), []
    for snap in _latest_snapshots():
        for v in snap.get("videos", []):
            if v.get("id") in seen:
                continue
            seen.add(v.get("id"))
            kw = keywords(v.get("title", "") + " " + " ".join(v.get("hashtags", [])))
            overlap = len(ref & kw)
            if overlap:
                out.append({"title": v.get("title"), "platform": v.get("platform"), "views": v.get("views"),
                            "views_per_hour": v.get("views_per_hour"), "hashtags": v.get("hashtags", [])[:8],
                            "overlap": overlap})
    out.sort(key=lambda x: (x["overlap"], x.get("views_per_hour") or 0), reverse=True)
    return out[:k]
