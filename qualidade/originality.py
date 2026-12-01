"""Anti-repetição (política do YouTube contra conteúdo "repetitivo / produzido em massa", que derruba a monetização).

Compara cada vídeo com os vídeos recentes do canal (data/history.json, mais a memória do Roteirista) em:
texto do roteiro, gancho, fórmula do título, combinação gancho+estrutura, e imagens (hash perceptual dos quadros).
Só o vídeo de hoje é cobrado: entre slots do mesmo dia, o de número maior é que tem de mudar."""
from __future__ import annotations
import difflib
import json
import os
import re
from datetime import date, timedelta
from pathlib import Path

import config as C

STOP = set("""a an the and or but if then so of to in on at for with by from as is are was were be been being it its
this that these those you your yours i me my we our they them their he she his her not no do does did have has had
will would can could should just than too very more most into out up down over about what which who whom how why
when where all any some each every there here also only own same such s t don gonna get got like really""".split())


def _w(t: str) -> list[str]:
    return re.findall(r"[a-z0-9$%']+", (t or "").lower())


def _jac(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def text_sim(a: str, b: str) -> float:
    """Mesma medida do Roteirista: máx(Jaccard de trigramas, Jaccard de palavras de conteúdo)."""
    wa, wb = _w(a), _w(b)
    tri = _jac({tuple(wa[i:i + 3]) for i in range(len(wa) - 2)}, {tuple(wb[i:i + 3]) for i in range(len(wb) - 2)})
    con = _jac({x for x in wa if x not in STOP and len(x) > 2}, {x for x in wb if x not in STOP and len(x) > 2})
    return round(max(tri, con), 3)


PRON = {"he", "she", "they", "him", "her", "them", "his", "their", "i", "me", "my", "we", "our"}


def skeleton(title: str) -> list[str]:
    """Fórmula do título: números viram #, nomes próprios/palavras de conteúdo viram _, ficam as palavras-molde.
    'He paid $27M for insurance. It paid him $2.6B.' -> he paid # for _ it paid him #"""
    out = []
    for tok in re.findall(r"[$€]?\d[\d,.]*(?:[kmb%]\b)?|[a-z']+", title or "", re.I):
        low = tok.lower()
        if low in PRON:
            out.append("P")
        elif low in ("a", "an", "the"):
            continue
        elif re.match(r"[$€]?\d", tok):
            out.append("#")
        elif low in STOP or low in {"why", "how", "what", "stop", "never", "always", "secret", "nobody", "everyone",
                                     "one", "only", "really", "costs", "paid", "lost", "saved", "makes"}:
            out.append(low)
        else:
            out.append("_")
    # junta "_ _ _" em um "_" (o assunto), o que sobra é o molde
    sk = []
    for t in out:
        if not (t == "_" and sk and sk[-1] == "_"):
            sk.append(t)
    return sk


def skel_sim(a: str, b: str) -> float:
    sa, sb = skeleton(a), skeleton(b)
    if len(sa) < 3 or len(sb) < 3:
        return 0.0
    return round(difflib.SequenceMatcher(None, sa, sb, autojunk=False).ratio(), 3)


# ------------------------------------------------------------------ hash perceptual dos quadros
def dhash(path: Path) -> str:
    from PIL import Image
    im = Image.open(path).convert("L").resize((9, 8))
    px = list(im.getdata())
    bits = 0
    for r in range(8):
        for c in range(8):
            bits = (bits << 1) | (px[r * 9 + c] > px[r * 9 + c + 1])
    return f"{bits:016x}"


def ham(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


# ------------------------------------------------------------------ histórico
HIST = Path(os.environ.get("QA_HISTORY", C.DATA / "history.json"))


def load_history() -> list[dict]:
    hist = json.loads(HIST.read_text()) if HIST.exists() else []
    have = {(h["date"], int(h["slot"])) for h in hist}
    mem = C.AGENTES / "roteirista" / "data" / "memory.json"
    if mem.exists():  # roteiros anteriores ao QA (sem quadros)
        for m in json.loads(mem.read_text()):
            k = (m.get("date"), int(m.get("slot") or 0))
            if k not in have and m.get("date"):
                hist.append({"date": m["date"], "slot": int(m.get("slot") or 0), "title": m.get("title", ""),
                             "hook": m.get("hook", ""), "hook_type": m.get("hook_type"),
                             "structure": m.get("structure"), "body": m.get("full_voiceover", ""),
                             "seo_title": "", "frames": [], "source": "roteirista"})
    return hist


def save_record(rec: dict) -> None:
    hist = json.loads(HIST.read_text()) if HIST.exists() else []
    hist = [h for h in hist if not (h["date"] == rec["date"] and int(h["slot"]) == int(rec["slot"]))] + [rec]
    hist.sort(key=lambda h: (h["date"], int(h["slot"])))
    HIST.parent.mkdir(parents=True, exist_ok=True)
    HIST.write_text(json.dumps(hist, ensure_ascii=False))


def record_of(c, frames_dir: Path | None) -> dict:
    s = c.script or {}
    body = " ".join(b.get("voiceover", "") for b in s.get("beats", []) if b.get("section") != "cta") \
        or s.get("full_voiceover", "")
    frames = []
    if frames_dir and frames_dir.exists():
        frames = [{"shot": p.stem, "h": dhash(p)} for p in sorted(frames_dir.glob("*.jpg")) if p.stem != "fim"]
    return {"date": c.day, "slot": c.slot, "title": s.get("title", ""), "hook": s.get("hook", ""),
            "hook_type": s.get("hook_type"), "structure": s.get("structure"), "body": body,
            "seo_title": ((c.seo or {}).get("youtube") or {}).get("title", ""), "frames": frames, "source": "qa"}


def earlier(hist: list[dict], rec: dict, days: int) -> list[dict]:
    cut = (date.fromisoformat(rec["date"]) - timedelta(days=days)).isoformat()
    return [h for h in hist if cut <= h["date"] < rec["date"]
            or (h["date"] == rec["date"] and int(h["slot"]) < int(rec["slot"]))]


def check(c, rec: dict, R) -> list[dict]:
    hist = load_history()
    past = earlier(hist, rec, C.ORIG_WINDOW_DAYS)
    out = []
    if not rec["title"]:
        return out

    def top(field, fn):
        sc = [(fn(rec[field], h.get(field, "")), h) for h in past if h.get(field)]
        return max(sc, key=lambda x: x[0]) if sc else (0.0, None)

    s, h = top("body", text_sim)
    out.append(R("roteiro original (não repete vídeo recente)", s < C.ORIG_BODY_MAX,
                 f"semelhança {s:.2f} (máx. {C.ORIG_BODY_MAX}) com {h['date']} slot {h['slot']} '{h['title']}'" if h
                 else "sem histórico", "scriptwriter", "script"))
    s, h = top("hook", text_sim)
    out.append(R("gancho original", s < C.ORIG_HOOK_MAX,
                 f"semelhança {s:.2f} (máx. {C.ORIG_HOOK_MAX}) com o gancho de {h['date']} slot {h['slot']}: "
                 f"'{h['hook'][:90]}'" if h else "sem histórico", "scriptwriter", "script"))
    s, h = top("title", skel_sim)
    out.append(R("título não repete a mesma fórmula", s < C.ORIG_TITLE_SKEL_MAX,
                 f"molde '{' '.join(skeleton(rec['title']))}' = {s:.2f} com '{h['title']}' ({h['date']})" if h
                 else "sem histórico", "scriptwriter", "script"))
    if rec["seo_title"]:
        sc = [(skel_sim(rec["seo_title"], x.get("seo_title", "")), x) for x in past if x.get("seo_title")]
        s, h = max(sc, key=lambda x: x[0]) if sc else (0.0, None)
        out.append(R("título do YouTube não repete fórmula", s < C.ORIG_TITLE_SKEL_MAX,
                     f"{s:.2f} com '{h['seo_title']}' ({h['date']})" if h else "sem histórico", "seo", "seo"))
    # combinação gancho+estrutura: variar dentro do dia e nos últimos vídeos
    pair = (rec.get("hook_type"), rec.get("structure"))
    if all(pair):
        same_day = [x for x in past if x["date"] == rec["date"] and (x.get("hook_type"), x.get("structure")) == pair]
        last = sorted(past, key=lambda x: (x["date"], int(x["slot"])))[-C.ORIG_PAIR_LAST_N:]
        n = sum(1 for x in last if (x.get("hook_type"), x.get("structure")) == pair)
        ok = not same_day and n < C.ORIG_PAIR_MAX
        out.append(R("formato variado (gancho + estrutura)", ok,
                     f"'{pair[0]} + {pair[1]}' já usado {n}x nos últimos {len(last)} vídeos"
                     + (f" e hoje no slot {same_day[0]['slot']}" if same_day else ""), "scriptwriter", "script"))
    # imagens recicladas de outros vídeos
    if rec["frames"]:
        pool = [(f["h"], x) for x in past for f in x.get("frames", [])]
        dup = []
        for f in rec["frames"]:
            m = next((x for hh, x in pool if ham(f["h"], hh) <= C.ORIG_FRAME_HAMMING), None)
            if m:
                dup.append((f["shot"], m))
        frac = len(dup) / len(rec["frames"])
        srcs = sorted({f"{x['date']} slot {x['slot']}" for _, x in dup})[:4]
        # estilo toon (aprovado em 2026-11-30): fundos e bonecos são reutilizados de propósito; o limite é maior
        dup_max = C.ORIG_FRAME_DUP_MAX
        if (getattr(c, "vitem", None) or {}).get("engine") in ("toon", "traco"):
            # o elenco e os 10 cenários são o "estúdio" do canal: o que não pode é um vídeo parecer cópia de OUTRO
            # vídeo. Mede-se então o vídeo antigo mais parecido (não a soma de todos), com limite de 50%.
            per = {}
            for shot, x in [(f["shot"], x) for f in rec["frames"] for x in past
                            if any(ham(f["h"], g["h"]) <= C.ORIG_FRAME_HAMMING for g in x.get("frames", []))]:
                per.setdefault((x["date"], x["slot"]), []).append(shot)
            worst = max(per.items(), key=lambda kv: len(kv[1]), default=None)
            dup = [(s_, {"date": worst[0][0], "slot": worst[0][1]}) for s_ in worst[1]] if worst else []
            frac = len(dup) / len(rec["frames"])
            srcs = [f"{worst[0][0]} slot {worst[0][1]}"] if worst else []
            dup_max = 0.5
        out.append(R("imagens não recicladas de vídeos recentes", frac <= dup_max,
                     f"{frac:.0%} dos quadros quase iguais a {srcs} (máx. {dup_max:.0%}); tomadas "
                     f"{[int(s) for s, _ in dup if s.isdigit()][:20]}", "video_creator", "visual_variety"))
        # dentro do próprio vídeo: a mesma imagem em muitas tomadas
        hs = [f["h"] for f in rec["frames"]]
        rep = sum(1 for i, a in enumerate(hs) if any(ham(a, b) <= C.ORIG_FRAME_HAMMING for b in hs[:i]))
        out.append(R("tomadas variadas dentro do vídeo", rep / len(hs) <= C.ORIG_SELF_DUP_MAX,
                     f"{rep}/{len(hs)} tomadas repetem uma imagem anterior", "video_creator", "visual_variety",
                     severity="warn"))
    # frases-modelo coladas em todo vídeo (exceto o CTA)
    sents = [x.strip() for x in re.split(r"(?<=[.!?])\s+", rec["body"]) if len(_w(x)) >= 6]
    boiler = [x for x in sents if sum(1 for h in past if " ".join(_w(x)) in " ".join(_w(h.get("body", "")))) >= 2]
    out.append(R("sem frases-modelo repetidas", not boiler, f"frases já usadas em 2+ vídeos: {boiler[:3]}",
                 "scriptwriter", "script", severity="warn"))
    return out
