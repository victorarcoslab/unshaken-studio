"""Junta, para cada post, tudo que os outros agentes decidiram (pauta, roteiro, narração, vídeo, SEO, horário)
com o que aconteceu (views, retenção, engajamento). Uma linha por post em data/dataset.json."""
from __future__ import annotations
import json
import math
import re
import statistics
from functools import lru_cache
from pathlib import Path

import settings as S

TOPIC_CATS = [   # ordem importa: primeira que bater (canal estoico)
    ("work", r"boss|cowork|job|fired|laid off|promotion|office|meeting|career|interview|client|deadline|burnout"),
    ("love", r"breakup|ex\b|dating|ghost|heartbreak|marriage|divorce|partner|girlfriend|boyfriend|wife|husband|cheat"),
    ("family", r"parent|mother|father|mom\b|dad\b|sibling|brother|sister|\bson\b|daughter|family|in-law"),
    ("friends_social", r"friend|betray|gossip|insult|disrespect|rude|criticism|envy|jealous|social media|comparison|lonel"),
    ("money", r"debt|broke|money|bill|rent|bankrupt|lost everything|salary"),
    ("anxiety_worry", r"anxi|worry|overthink|panic|fear|sleepless|stress|what if"),
    ("anger", r"anger|angry|rage|temper|revenge|grudge|resent"),
    ("loss_grief", r"grief|death|died|funeral|loss\b|mortality|memento"),
    ("discipline", r"disciplin|procrastinat|habit|lazy|motivation|focus|phone addiction|temptation|comfort"),
    ("failure", r"fail|reject|mistake|embarrass|exam|lost the|regret"),
]


def topic_category(text: str) -> str:
    t = (text or "").lower()
    for name, pat in TOPIC_CATS:
        if re.search(pat, t):
            return name
    return "other"


@lru_cache(maxsize=None)
def _json(path: str):
    p = Path(path)
    return json.loads(p.read_text()) if p.exists() else None


def _by_slot(items, key="slot"):
    return {int(i[key]): i for i in (items or [])}


def sources(day: str, slot: int) -> dict:
    sc = _json(str(S.SCRIPTS / f"{day}.json")) or {}
    seo = _json(str(S.SEO / f"{day}.json")) or {}
    ho = _json(str(S.HANDOFF / f"{day}.json")) or {}
    au = _json(str(S.AUDIO / day / "manifest.json")) or {}
    vi = _json(str(S.VIDEOS / day / "manifest.json")) or {}
    return {"script": _by_slot(sc.get("scripts")).get(slot, {}), "seo": _by_slot(seo.get("items")).get(slot, {}),
            "topic": _by_slot(ho.get("topics")).get(slot, {}), "audio": _by_slot(au.get("items")).get(slot, {}),
            "video": _by_slot(vi.get("items")).get(slot, {})}


def _bucket(x, edges, labels):
    if x is None:
        return None
    for e, lab in zip(edges, labels):
        if x < e:
            return lab
    return labels[-1]


NUM = re.compile(r"\d|\$|\bone\b|\btwo\b|\bthree\b|\bfive\b|\bten\b|hundred|thousand|million|billion|percent", re.I)


def title_features(title: str) -> dict:
    t = title or ""
    return {
        "title_len": _bucket(len(t), [35, 50, 65], ["<35", "35-49", "50-64", "65+"]),
        "title_has_number": bool(re.search(r"\d|\$", t)),
        "title_has_money": "$" in t,
        "title_question": t.strip().endswith("?"),
        "title_you": bool(re.search(r"\byou(r)?\b", t, re.I)),
        "title_two_part": bool(re.search(r"[.:—–-]\s+\S", t)),
        "title_starts": (re.findall(r"[A-Za-z$0-9']+", t)[:1] or [""])[0].lower(),
    }


def features(day: str, slot: int, post: dict) -> dict:
    src = sources(day, slot)
    s, seo, tp, au, vi = src["script"], src["seo"], src["topic"], src["audio"], src["video"]
    dur = vi.get("duration_sec") or au.get("duration_sec") or s.get("est_duration_sec") or post.get("duration")
    dur = float(dur) if dur else None
    hook = s.get("hook", "")
    yt = seo.get("youtube", {}) or {}
    tt = seo.get("tiktok", {}) or {}
    title = yt.get("title") or post.get("title") or s.get("title", "")
    tags = [h.lower().lstrip("#") for h in (tt.get("hashtags") or s.get("hashtags") or [])]
    topic_text = " ".join([tp.get("working_title", ""), tp.get("summary", ""), seo.get("primary_keyword", ""),
                           s.get("title", "")])
    src_platforms = sorted({x.get("platform") for x in tp.get("sources", []) if isinstance(x, dict)} - {None})
    f = {
        # Roteirista
        "hook_type": s.get("hook_type"), "structure": s.get("structure"),
        "cta_type": (s.get("cta") or {}).get("type"),
        "length": _bucket(dur, [65, 72, 80, 88], ["60-64s", "65-71s", "72-79s", "80-87s", "88s+"]),
        "hook_words": _bucket(len(hook.split()) if hook else None, [8, 13], ["<=7", "8-12", "13+"]),
        "hook_has_number": bool(NUM.search(hook)) if hook else None,
        "hook_says_you": bool(re.search(r"\byou(r)?\b", hook, re.I)) if hook else None,
        "retention_devices": _bucket(len(s.get("retention_devices") or []) if s else None, [3, 5], ["0-2", "3-4", "5+"]),
        "n_characters": len(s.get("characters") or []) or None,
        "has_disclaimer": bool(s.get("disclaimer")) if s else None,
        # Caçador
        "topic_category": topic_category(topic_text),
        "format": tp.get("format"),
        "trend_score": _bucket(tp.get("trend_score"), [50, 70, 85], ["<50", "50-69", "70-84", "85+"]),
        "trend_confidence": tp.get("confidence"),
        "trend_source": "+".join(src_platforms) or None,
        # Rei do SEO
        **title_features(title),
        "primary_keyword": (seo.get("primary_keyword") or "").lower() or None,
        "n_tags": _bucket(len(yt.get("tags") or []), [8, 12], ["<8", "8-11", "12+"]) if seo else None,
        "cover_words": _bucket(len((tt.get("cover_text") or "").split()) or None, [4, 6], ["<=3", "4-5", "6+"]),
        "hashtags": tags,
        # Criador de Vídeos
        "image_provider": vi.get("image_provider"),
        "shots_per_10s": _bucket(round(10 * vi["shots"] / dur, 1) if vi.get("shots") and dur else None,
                                 [3.5, 4.5], ["<3.5", "3.5-4.4", "4.5+"]),
        "music": (vi.get("audio") or {}).get("music"),
        # Horário (controle: o Publicador cuida dele, aqui só tira o efeito do resto)
        "hour_block": _bucket(post.get("local_hour"), [11, 15, 19], ["7-10h", "11-14h", "15-18h", "19-23h"]),
        "weekend": (post.get("weekday") or 0) >= 5,
    }
    meta = {"title": title, "script_title": s.get("title"), "hook": hook, "duration_sec": dur,
            "topic_title": tp.get("working_title"), "trend_score_raw": tp.get("trend_score"),
            "beats": [{"section": b.get("section"), "start": b.get("start"), "end": b.get("end"),
                       "voiceover": b.get("voiceover", "")} for b in au.get("beats", [])],
            "words": [[w.get("start"), w.get("end"), w.get("text")] for w in au.get("words", [])]}
    return f, meta


# ------------------------------------------------------------------------------------------- resultados
def views_24h(post: dict) -> float | None:
    if post.get("views_24h") is not None:
        return float(post["views_24h"])
    snaps = [x for x in post.get("snapshots", []) if 16 <= x.get("age_h", 0) <= 40 and x.get("views") is not None]
    if not snaps:   # só mediram depois (ex.: post feito à mão): aceita até 72 h, corrigindo pela idade
        snaps = [x for x in post.get("snapshots", []) if 40 < x.get("age_h", 0) <= 72 and x.get("views") is not None]
    if not snaps:
        return None
    x = min(snaps, key=lambda x: abs(x["age_h"] - 24))
    return x["views"] * (24 / x["age_h"]) ** 0.7


def _curve_at(curve, ratio):
    if not curve:
        return None
    pts = sorted(curve)
    for (r0, w0, _), (r1, w1, _) in zip(pts, pts[1:]):
        if r0 <= ratio <= r1:
            return w0 + (w1 - w0) * ((ratio - r0) / (r1 - r0) if r1 > r0 else 0)
    return pts[0][1] if ratio < pts[0][0] else pts[-1][1]


def outcomes(post: dict, deep: dict | None, dur: float | None) -> dict:
    last = (post.get("snapshots") or [{}])[-1]
    tot = (deep or {}).get("totals") or {}
    views = tot.get("views") or last.get("views")
    likes = tot.get("likes", last.get("likes")) or 0
    comments = tot.get("comments", last.get("comments")) or 0
    shares = tot.get("shares", last.get("shares")) or 0
    o = {"views": views, "views_24h": views_24h(post), "likes": likes, "comments": comments, "shares": shares,
         "subs": tot.get("subscribersGained")}
    if views:
        o["eng_per_1k"] = round(1000 * (likes + comments + shares) / views, 2)
        if tot.get("subscribersGained") is not None:
            o["subs_per_1k"] = round(1000 * (tot["subscribersGained"] - (tot.get("subscribersLost") or 0)) / views, 3)
        if tot.get("engagedViews") is not None:
            o["engaged_rate"] = round(tot["engagedViews"] / views, 4)
    if tot.get("averageViewPercentage") is not None:
        o["apv"] = float(tot["averageViewPercentage"])
    elif last.get("avg_watch_s") is not None and dur and views:       # TikTok (via Zernio)
        o["apv"] = round(100 * float(last["avg_watch_s"]) / dur, 2)
        o["avg_watch_s"] = float(last["avg_watch_s"])
    if last.get("completion_rate") is not None and views:
        o["completion"] = float(last["completion_rate"])
    curve = (deep or {}).get("curve")
    if curve and dur:
        o["hook_hold"] = round(_curve_at(curve, min(1.0, S.HOOK_SEC / dur)), 4)
        o["end_hold"] = round(_curve_at(curve, 0.97), 4)
    tr = (deep or {}).get("traffic") or {}
    if tr:
        total = sum(tr.values()) or 1
        o["search_share"] = round(tr.get("YT_SEARCH", 0) / total, 4)
        o["traffic"] = tr
    return o


def build_dataset(posts: list[dict], metrics: dict) -> list[dict]:
    rows = []
    for p in posts:
        if p.get("state") != "published" or not p.get("date"):
            continue
        f, meta = features(p["date"], int(p["slot"]), p)
        deep = (metrics.get(p["key"]) or {}).get("deep")
        o = outcomes(p, deep, meta["duration_sec"])
        rows.append({"key": p["key"], "date": p["date"], "slot": int(p["slot"]), "platform": p["platform"],
                     "platform_id": p.get("platform_id"), "publish_at_utc": p.get("publish_at_utc"),
                     "features": f, "meta": meta, "outcomes": o,
                     "curve": (deep or {}).get("curve"), "mock": bool(p.get("mock")),
                     "_snaps": [{"age_h": x.get("age_h", 0)} for x in p.get("snapshots", [])]})
    # TikTok com 0 views: o Zernio às vezes demora a sincronizar. Até 48 h = "aguardando sincronização" (sem medida);
    # depois disso = "not_distributed": fica fora do aprendizado e vai para o relatório (o Publicador investiga).
    # YouTube com poucas views É sinal real (o próprio YouTube distribuiu pouco): fica na análise (perf limitado).
    for r in rows:
        if r["platform"] != "tiktok" or (r["outcomes"].get("views") or 0) > 0:
            continue
        age_h = max([x.get("age_h", 0) for x in r.get("_snaps", [])] or [0])
        r["excluded"] = "not_distributed" if age_h >= S.ZERO_VIEWS_GRACE_H else "awaiting_sync"
        r["outcomes"] = {k: x for k, x in r["outcomes"].items() if k in ("views", "likes", "comments", "shares")}
    # perf = log(views 24h) - mediana dos 15 anteriores da mesma plataforma (mesma régua do Publicador)
    for plat in {r["platform"] for r in rows}:
        mine = sorted([r for r in rows if r["platform"] == plat and r["outcomes"].get("views_24h") is not None
                       and not r.get("excluded")],
                      key=lambda r: r["publish_at_utc"] or "")
        hist: list[float] = []
        for r in mine:
            lv = math.log1p(r["outcomes"]["views_24h"])
            base = hist[-15:] if len(hist) >= 3 else [math.log1p(x["outcomes"]["views_24h"]) for x in mine]
            r["outcomes"]["perf"] = round(max(-S.PERF_CLIP, min(S.PERF_CLIP, lv - statistics.median(base))), 4)
            hist.append(lv)
    for r in rows:
        r.pop("_snaps", None)
    return rows
