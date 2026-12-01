"""Criador de Séries (agente 11): transforma os vídeos que foram bem em séries (Parte 2, 3...).

Trabalha com o Analista de Desempenho (lê as mesmas métricas) e entrega a DEMANDA da sequência ao Roteirista
pela gaveta: a pauta da Parte N entra no handoff de uma data da gaveta (hoje+4 .. hoje+10, fora do buffer de 3 dias),
com o campo `series`, e o Roteirista escreve o roteiro na rodada de hora em hora.

  python series.py run                 scan + place + status (o que a rodada de hora em hora roda)
  python series.py scan                mede os vídeos postados e abre demandas para os que foram bem
  python series.py context             dossiê para a sessão escrever a pauta (brief) de cada demanda aberta
  python series.py add-brief FILE      valida e grava o brief (JSON = 1 pauta VideoTopic, ver SERIES.md)
  python series.py place               coloca os briefs prontos na gaveta (handoff de uma data futura)
  python series.py status              séries, partes e demandas
  python series.py writer-brief --date D --slot N   bloco que o Roteirista lê (cli.py context chama sozinho)

Só lê e escreve arquivos; sem rede, sem API paga. Nunca pergunta nada ao the owner.
"""
from __future__ import annotations
import argparse
import json
import math
import re
import shutil
import statistics
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
A = HERE.parent                                   # agentes/
STATE = HERE / "data" / "series.json"
DISPLACED = HERE / "data" / "displaced"
HANDOFF = A / "cacador-de-tendencias/data/handoff"
SCRIPTS = A / "roteirista/data/scripts"
POSTS = A / "publicador/data/posts.json"
METRICS = A / "analista-de-desempenho/data/metrics.json"
DATASET = A / "analista-de-desempenho/data/dataset.json"
UTC = timezone.utc

# ---------------------------------------------------------------- regras ("foi bem")
# Canal novo: a régua é RELATIVA à mediana do próprio canal (views nas primeiras ~24 h), com um piso absoluto
# para não abrir série por causa de 8 views contra 3.
MIN_AGE_H = 24          # só julga vídeo com 24 h+ no ar
BASE_MIN_N = 3          # outros vídeos medidos necessários para ter mediana do canal
RATIO_HIT = 2.0         # 2x a mediana do canal = foi bem
RATIO_ENGAGED = 1.5     # 1,5x a mediana + engajamento/retencao forte = foi bem
RATIO_PROMISED = 1.3    # o vídeo prometeu "Part 2" no CTA: régua menor (não deixar promessa no vácuo)
ENG_RATE = 0.05         # (likes+comments+shares)/views
APV_STRONG = 80.0       # % médio assistido (quando o Analista tiver)
MIN_VIEWS = 50          # piso com mediana
MIN_VIEWS_PROMISED = 30
MIN_VIEWS_NO_BASE = 100 # sem mediana ainda (canal muito novo): só abre com 100+ views em 24 h
LATE_RATIO, LATE_MIN = 3.0, 150   # "late bloomer": total atual >= 3x a mediana de 24 h
# ---------------------------------------------------------------- limites (canal não pode virar repetitivo)
MAX_PARTS = 4           # Parte 4 é a última
MAX_OPEN = 2            # sequências ainda não publicadas ao mesmo tempo
MAX_NEW_PER_DAY = 1     # novas demandas por dia (UTC)
PLACE_FROM, PLACE_TO = 8, 10   # dias à frente: fora do buffer de 7 dias (era 4 com buffer de 3), dentro da gaveta
SAME_SERIES_TOPIC_MAX = 0.6    # pauta da Parte N vs partes anteriores: pode ter o mesmo tema, não o mesmo ângulo


def now():
    return datetime.now(UTC)


def today() -> str:
    return now().date().isoformat()


def load(p, default=None):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return default


def write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False))
    tmp.replace(p)


def state() -> dict:
    s = load(STATE) or {}
    s.setdefault("schema_version", "1.0")
    s.setdefault("series", [])
    s.setdefault("log", [])
    return s


def log(s: dict, msg: str) -> None:
    s["log"] = (s["log"] + [{"t": now().isoformat(timespec="seconds"), "msg": msg}])[-200:]
    print(msg)


# ---------------------------------------------------------------- ligação com os outros agentes
def membership() -> dict:
    """(date, slot) -> (series_id, part) para toda parte com data/slot conhecida."""
    out = {}
    for se in state()["series"]:
        for p in se["parts"]:
            if p.get("date") and p.get("slot"):
                out[(p["date"], int(p["slot"]))] = (se["id"], p["part"])
    return out


def series_of(date: str, slot) -> str | None:
    try:
        return membership().get((date, int(slot)), (None,))[0]
    except Exception:
        return None


def script_for(date: str, slot: int) -> dict | None:
    d = load(SCRIPTS / f"{date}.json") or {}
    return next((x for x in d.get("scripts", []) if x.get("slot") == slot), None)


def topic_for(date: str, slot: int) -> dict | None:
    h = load(HANDOFF / f"{date}.json") or {}
    return next((t for t in h.get("topics", []) if t.get("slot") == slot), None)


# ---------------------------------------------------------------- medição
def _views_at(post: dict, hours: float):
    snaps = [s for s in post.get("snapshots", []) if s.get("age_h") is not None]
    later = [s for s in snaps if s["age_h"] >= hours]
    if later:
        s = min(later, key=lambda s: s["age_h"])
        return s.get("views") or 0, s
    return None, (snaps[-1] if snaps else None)


def _analyst_rows() -> dict:
    rows = load(DATASET) or []
    return {r.get("key"): r for r in rows if isinstance(r, dict)}


def measure() -> list[dict]:
    """Uma linha por post (youtube/tiktok) com views em 24 h, views atuais, engajamento e régua do canal."""
    posts = [p for p in (load(POSTS) or []) if isinstance(p, dict) and p.get("publish_at_utc")]
    metrics = (load(METRICS) or {}).get("youtube", {})
    arows = _analyst_rows()
    rows = []
    for p in posts:
        try:
            pub = datetime.fromisoformat(p["publish_at_utc"].replace("Z", "+00:00"))
        except Exception:
            continue
        age = (now() - pub).total_seconds() / 3600
        v24, last = _views_at(p, MIN_AGE_H)
        cur = (last or {}).get("views") or 0
        pid = p.get("platform_id") or ""
        m = metrics.get(pid, {}) if p.get("platform") == "youtube" else {}
        cur = max(cur, m.get("views") or 0)
        likes = max((last or {}).get("likes") or 0, m.get("likes") or 0)
        comments = max((last or {}).get("comments") or 0, m.get("comments") or 0)
        if v24 is None and age >= MIN_AGE_H and last and last.get("age_h", 0) >= MIN_AGE_H * 0.75:
            v24 = last.get("views") or 0
        a = arows.get(p.get("key")) or {}
        o = a.get("outcomes") or {}
        rows.append({"key": p.get("key"), "date": p.get("date"), "slot": p.get("slot"), "platform": p.get("platform"),
                     "title": p.get("title"), "state": p.get("state"), "age_h": round(age, 1), "views24": v24,
                     "views_now": cur, "eng_rate": round((likes + comments) / cur, 3) if cur else None,
                     "apv": o.get("apv"), "subs_per_1k": o.get("subs_per_1k"),
                     "url": p.get("url") or (f"https://youtube.com/shorts/{pid}" if pid and p.get("platform") == "youtube" else None)})
    by_pf = {}
    for r in rows:
        if r["views24"] is not None and r["age_h"] >= MIN_AGE_H:
            by_pf.setdefault(r["platform"], []).append(r)
    for r in rows:
        others = [x["views24"] for x in by_pf.get(r["platform"], []) if x["key"] != r["key"]][-40:]
        r["baseline"] = statistics.median(others) if len(others) >= BASE_MIN_N else None
        b = max(r["baseline"] or 0, 1)
        r["ratio"] = round(r["views24"] / b, 2) if r["views24"] is not None and r["baseline"] is not None else None
    return rows


def promised_part2(date: str, slot: int) -> bool:
    s = script_for(date, slot) or {}
    cta = s.get("cta") or {}
    return cta.get("type") == "follow_for_part_2" or bool(re.search(r"\bpart (2|two)\b", cta.get("text", ""), re.I))


def verdict(r: dict) -> tuple[bool, str]:
    """(foi bem?, motivo em português)."""
    if r["age_h"] < MIN_AGE_H or r["views24"] is None:
        return False, f"cedo demais ({r['age_h']} h no ar)"
    v, ratio, base = r["views24"], r["ratio"], r["baseline"]
    if base is None:
        if v >= MIN_VIEWS_NO_BASE:
            return True, f"{v} views em 24 h (canal ainda sem mediana; piso {MIN_VIEWS_NO_BASE})"
        return False, f"{v} views em 24 h; sem mediana do canal ainda, precisa de {MIN_VIEWS_NO_BASE}+"
    if ratio >= RATIO_HIT and v >= MIN_VIEWS:
        return True, f"{v} views em 24 h = {ratio}x a mediana do canal ({base:.0f})"
    strong = [x for x in (
        r["eng_rate"] is not None and r["eng_rate"] >= ENG_RATE and f"engajamento {r['eng_rate']:.0%}",
        r["apv"] is not None and r["apv"] >= APV_STRONG and f"retenção {r['apv']:.0f}%",
        r["subs_per_1k"] is not None and r["subs_per_1k"] >= 5 and f"{r['subs_per_1k']} inscritos/1k") if x]
    if ratio >= RATIO_ENGAGED and v >= MIN_VIEWS and strong:
        return True, f"{v} views = {ratio}x a mediana ({base:.0f}) + " + ", ".join(strong)
    if promised_part2(r["date"], r["slot"]) and ratio >= RATIO_PROMISED and v >= MIN_VIEWS_PROMISED:
        return True, f"prometeu Parte 2 no CTA e fez {ratio}x a mediana ({v} views)"
    if r["views_now"] >= LATE_MIN and r["views_now"] >= LATE_RATIO * max(base, 1):
        return True, f"cresceu depois: {r['views_now']} views no total = {r['views_now'] / max(base, 1):.1f}x a mediana"
    return False, f"{v} views em 24 h = {ratio}x a mediana ({base:.0f}); precisa de {RATIO_HIT}x e {MIN_VIEWS}+"


# ---------------------------------------------------------------- scan: abre demandas
def _open_parts(s):
    return [(se, p) for se in s["series"] for p in se["parts"] if p["state"] not in ("published", "dropped")
            and p["part"] > 1]


def _refresh(s: dict) -> None:
    """Avança o estado das partes: placed -> scripted -> published."""
    posted = {(p.get("date"), p.get("slot")) for p in (load(POSTS) or []) if isinstance(p, dict)
              and p.get("state") in ("scheduled", "published")}
    for se in s["series"]:
        for p in se["parts"]:
            if p["state"] in ("placed", "scripted") and p.get("date"):
                t = topic_for(p["date"], p["slot"])
                if not t or (t.get("series") or {}).get("id") != se["id"]:
                    log(s, f"{se['id']} parte {p['part']}: pauta sumiu do handoff de {p['date']}; volta para ser colocada")
                    p.update(state="briefed", date=None, slot=None)
                    continue
                sc = script_for(p["date"], p["slot"])
                if sc and p["state"] == "placed":
                    p["state"], p["title"] = "scripted", sc.get("title")
                    log(s, f"{se['id']} parte {p['part']}: roteiro pronto \"{sc.get('title')}\"")
                if (p["date"], p["slot"]) in posted:
                    p["state"] = "published"
                    log(s, f"{se['id']} parte {p['part']}: agendada/publicada")


def cmd_scan(verbose=True) -> dict:
    s = state()
    _refresh(s)
    rows = measure()
    by_vid = {}
    for r in rows:
        by_vid.setdefault((r["date"], r["slot"]), []).append(r)
    mem = membership()
    t0 = today()
    opened_today = sum(1 for se in s["series"] for p in se["parts"] if p["part"] > 1 and p.get("opened", "")[:10] == t0)
    cands = []
    for (d, sl), rs in by_vid.items():
        best = None
        for r in rs:
            ok, why = verdict(r)
            r["hit"], r["why"] = ok, why
            if ok and (best is None or (r["ratio"] or 0) > (best["ratio"] or 0)):
                best = r
        sid, part = mem.get((d, sl), (None, 1))
        se = next((x for x in s["series"] if x["id"] == sid), None)
        if se:
            for p in se["parts"]:
                if p.get("date") == d and p.get("slot") == sl:
                    p["result"] = [{k: r[k] for k in ("platform", "views24", "views_now", "ratio", "hit", "why")} for r in rs]
        if not best:
            continue
        if se and any(p["part"] > part for p in se["parts"]):
            continue                                  # a próxima parte já existe
        if part >= MAX_PARTS:
            continue
        cands.append((best, sid, part))
    cands.sort(key=lambda c: -(c[0]["ratio"] or c[0]["views24"] or 0))
    for best, sid, part in cands:
        if len(_open_parts(s)) >= MAX_OPEN or opened_today >= MAX_NEW_PER_DAY:
            log(s, f"vídeo bom {best['key']} ({best['why']}) espera: limite de sequências abertas/dia")
            break
        if sid is None:
            sc = script_for(best["date"], best["slot"]) or {}
            sid = "s-" + re.sub(r"[^a-z0-9]+", "-", (sc.get("title") or best["title"] or "serie").lower()).strip("-")[:40]
            s["series"].append({"id": sid, "created": now().isoformat(timespec="seconds"),
                                "title": sc.get("title") or best["title"],
                                "parts": [{"part": 1, "date": best["date"], "slot": best["slot"], "title": best["title"],
                                           "state": "published", "url": best.get("url")}]})
        se = next(x for x in s["series"] if x["id"] == sid)
        se["parts"].append({"part": part + 1, "state": "needs_brief", "opened": now().isoformat(timespec="seconds"),
                            "because": f"Parte {part} foi bem: {best['why']}", "parent_key": best["key"],
                            "date": None, "slot": None})
        opened_today += 1
        log(s, f"NOVA DEMANDA {sid} parte {part + 1}: {best['title']} ({best['why']})")
    write(STATE, s)
    if verbose:
        judged = [r for r in rows if r.get("why")]
        print(f"vídeos medidos: {len(rows)} posts; julgados {sum(1 for r in judged if r['age_h'] >= MIN_AGE_H)}; "
              f"foram bem: {sum(1 for r in judged if r.get('hit'))}")
        for r in sorted(judged, key=lambda r: r["key"] or "")[-10:]:
            print(f"  {'BOM ' if r['hit'] else '    '}{r['key']}: {r['why']}")
    return s


# ---------------------------------------------------------------- context / brief
SERIES_RULES = """Write the brief (the Trend Hunter topic format) for the NEXT PART of a series that performed well.
- 100% English, Stoicism for everyday life (a story, never a quote list), 60-90 s, truthful (never invent results for the first part).
- It must stand on its own: a viewer who never saw the earlier part must get full value. One recap line at most.
- It must deliver genuinely NEW value: the next step, the "what happened next", the deeper mechanism, the mistake
  people made after part 1, or the question viewers would ask next. Never re-tell part 1 with new numbers.
- If part 1 promised something in its CTA (e.g. "follow for part 2: how to build those 3 months"), deliver exactly that.
- working_title must contain "Part N" (e.g. "Part 2: ..."); keep the series' recognizable hook word, change the rest.
- Same characters may return (continuity is the point of a series); add the change they went through.
- Fields: the full VideoTopic schema (slot can be 0; the Series Creator picks the slot), plus
  "series_note": one sentence for the Scriptwriter on how to connect to the earlier part(s).
Save as drafts/<series_id>-part<N>.json and run `python series.py add-brief drafts/<series_id>-part<N>.json`."""


def _part_dossier(se: dict) -> str:
    out = []
    for p in sorted(se["parts"], key=lambda p: p["part"]):
        if not p.get("date"):
            continue
        sc = script_for(p["date"], p["slot"]) or {}
        tp = topic_for(p["date"], p["slot"]) or {}
        out.append(f"### Part {p['part']} ({p['date']} slot {p['slot']}): {sc.get('title') or p.get('title')}")
        if p.get("result"):
            out.append("results: " + "; ".join(f"{r['platform']} {r['views24']} views@24h, now {r['views_now']}, "
                                                f"{r['ratio']}x channel median" for r in p["result"]))
        if tp:
            out.append(f"topic angle: {tp.get('angle')}\nsummary: {tp.get('summary')}")
        if sc:
            out.append(f"hook ({sc.get('hook_type')}): {sc.get('hook')}\nstructure: {sc.get('structure')} | "
                       f"story_type: {sc.get('story_type')} | tone: {(sc.get('delivery') or {}).get('tone')}")
            out.append("characters: " + "; ".join(f"{c['name']} ({c['look']})" for c in sc.get("characters", [])))
            out.append(f"takeaway: {sc.get('takeaway')}")
            out.append(f"CTA ({(sc.get('cta') or {}).get('type')}): {(sc.get('cta') or {}).get('text')}")
            out.append("narration: " + (sc.get("full_voiceover") or ""))
    return "\n".join(out)


def cmd_context() -> None:
    s = state()
    todo = [(se, p) for se in s["series"] for p in se["parts"] if p["state"] == "needs_brief"]
    if not todo:
        print("No series demand needs a brief. Nothing to write.")
        return
    print("# SERIES CREATOR BRIEFING\n\n" + SERIES_RULES + "\n")
    for se, p in todo:
        print(f"\n## Demand: series {se['id']} -> Part {p['part']}\nwhy: {p['because']}\n")
        print(_part_dossier(se))
        print(f"\nCheck ideas first: `python ../cacador-de-tendencias/topic_dedup.py similar \"<title + angle>\"` "
              "(earlier parts of THIS series will show up; that is fine, anything else close is a duplicate).")
    sys.path.insert(0, str(A / "cacador-de-tendencias"))
    try:
        from schema import VideoTopic
        print("\n## VideoTopic JSON Schema\n" + json.dumps(VideoTopic.model_json_schema(), indent=1))
    except Exception:
        print("\n(see cacador-de-tendencias/schema.py VideoTopic for the fields)")


PT = re.compile(r"\b(não|você|vídeo|para|também|então|muito|está|são|porque|quando|dinheiro)\b", re.I)


def validate_brief(t: dict, se: dict, part: int) -> list[str]:
    errs = []
    sys.path.insert(0, str(A / "cacador-de-tendencias"))
    try:
        from schema import VideoTopic
        VideoTopic.model_validate({**t, "slot": t.get("slot") or 1})
    except Exception as e:
        errs.append(f"invalid VideoTopic: {str(e)[:400]}")
        return errs
    if not re.search(rf"\bpart {part}\b", t.get("working_title", ""), re.I):
        errs.append(f'working_title must contain "Part {part}"')
    if not 60 <= int(t.get("target_length_sec", 0)) <= 90:
        errs.append("target_length_sec must be 60-90")
    blob = " ".join(str(t.get(k, "")) for k in ("working_title", "angle", "summary", "series_note"))
    if PT.search(blob):
        errs.append("write everything in English")
    if len((t.get("series_note") or "").split()) < 6:
        errs.append("series_note: one sentence for the Scriptwriter on how to connect to the earlier part(s)")
    try:
        import topic_dedup as T
        cand = {**t, "series": {"id": se["id"], "part": part}}
        errs += T.problems_for([cand], None)
    except Exception as e:
        print(f"(dedup skipped: {e})", file=sys.stderr)
    return errs


def cmd_add_brief(path: str) -> None:
    raw = load(path)
    if not isinstance(raw, dict):
        sys.exit("REJECTED: file must be one JSON object (a VideoTopic + series_note)")
    s = state()
    todo = [(se, p) for se in s["series"] for p in se["parts"] if p["state"] == "needs_brief"]
    sid = raw.get("series_id") or (raw.get("series") or {}).get("id")
    pick = next(((se, p) for se, p in todo if se["id"] == sid), None) or (todo[0] if len(todo) == 1 else None)
    if not pick:
        sys.exit(f"REJECTED: say which series (\"series_id\"), open demands: {[se['id'] for se, _ in todo]}")
    se, p = pick
    t = {k: v for k, v in raw.items() if k not in ("series_id", "series")}
    errs = validate_brief(t, se, p["part"])
    if errs:
        print("REJECTED\n- " + "\n- ".join(errs))
        sys.exit(1)
    p["brief"], p["state"] = t, "briefed"
    log(s, f"{se['id']} parte {p['part']}: pauta pronta \"{t['working_title']}\"")
    write(STATE, s)
    print("OK: brief saved; `python series.py place` puts it in the drawer.")


# ---------------------------------------------------------------- place: entrega ao Roteirista pela gaveta
def _protected(d: str) -> bool:
    return (A / "narrador/data/audio" / d / "manifest.json").exists() or (A / "criador-de-videos/data/videos" / d).exists()


def _free_slot(d: str, slot: int, why: str) -> dict | None:
    """Tira da gaveta o roteiro (ainda não narrado) que vai ceder o lugar. Guarda cópia em data/displaced/."""
    sf = SCRIPTS / f"{d}.json"
    day = load(sf)
    old = next((x for x in (day or {}).get("scripts", []) if x.get("slot") == slot), None) if day else None
    stamp = now().strftime("%Y%m%dT%H%M%S")
    write(DISPLACED / f"{d}-slot{slot}-{stamp}.json", {"why": why, "topic": topic_for(d, slot), "script": old})
    if old:
        day["scripts"] = [x for x in day["scripts"] if x.get("slot") != slot]
        write(sf, day)
        mf = A / "roteirista/data/memory.json"
        mem = load(mf) or []
        write(mf, [m for m in mem if not (m.get("date") == d and m.get("slot") == slot)])
        try:
            subprocess.run([sys.executable, "cli.py", "export", "--date", d], cwd=A / "roteirista",
                           capture_output=True, timeout=60)
        except Exception:
            pass
    return old


def cmd_place() -> None:
    s = state()
    ready = [(se, p) for se in s["series"] for p in se["parts"] if p["state"] == "briefed"]
    if not ready:
        return
    taken = {p["date"] for se in s["series"] for p in se["parts"] if p.get("date") and p["part"] > 1}
    base = now().date()
    for se, p in ready:
        placed = False
        for k in range(PLACE_FROM, PLACE_TO + 1):
            d = (base + timedelta(days=k)).isoformat()
            hf = HANDOFF / f"{d}.json"
            h = load(hf)
            if not h or d in taken or _protected(d):
                continue
            mem = membership()
            topics = h.get("topics", [])
            free = [t for t in topics if (d, t["slot"]) not in mem and not t.get("series")]
            if not free:
                continue
            # prefere um slot ainda sem roteiro; senão o de tendência mais fraca
            free.sort(key=lambda t: (script_for(d, t["slot"]) is not None, t.get("trend_score", 0)))
            old_t = free[0]
            slot = old_t["slot"]
            why = f"{se['id']} part {p['part']} replaces this slot"
            _free_slot(d, slot, why)
            b = dict(p["brief"])
            note = b.pop("series_note", "")
            new_t = {**b, "slot": slot, "series": {"id": se["id"], "part": p["part"], "note": note,
                                                     "previous": [{"part": q["part"], "date": q["date"], "slot": q["slot"],
                                                                   "title": q.get("title"), "url": q.get("url")}
                                                                  for q in se["parts"] if q["part"] < p["part"] and q.get("date")]}}
            new_t.setdefault("risk_flags", [])
            new_t["risk_flags"] = list(new_t["risk_flags"]) + [
                f"SERIES Part {p['part']}: keep 'Part {p['part']}' in the post title; SEO: mention/link the earlier part in the description"]
            h["topics"] = sorted([t for t in topics if t["slot"] != slot] + [new_t], key=lambda t: t["slot"])
            write(hf, h)
            hist = A / "cacador-de-tendencias/data/history.json"
            hj = load(hist) or []
            write(hist, [x for x in hj if not (x.get("date") == d and x.get("title") == old_t.get("working_title"))]
                  + [{"date": d, "title": new_t["working_title"], "hashtags": new_t.get("hashtags", [])}])
            p.update(state="placed", date=d, slot=slot, title=new_t["working_title"],
                     placed=now().isoformat(timespec="seconds"), displaced=old_t.get("working_title"))
            taken.add(d)
            log(s, f"{se['id']} parte {p['part']} na gaveta: {d} vídeo {slot} (no lugar de \"{old_t.get('working_title')}\"); "
                   "o Roteirista escreve na próxima rodada")
            placed = True
            break
        if not placed:
            log(s, f"{se['id']} parte {p['part']}: nenhuma data livre de hoje+{PLACE_FROM} a hoje+{PLACE_TO}; tenta de novo na próxima rodada")
    write(STATE, s)


# ---------------------------------------------------------------- o que o Roteirista lê
def writer_brief(date: str, slot: int) -> str:
    t = topic_for(date, slot) or {}
    ser = t.get("series")
    if not ser:
        return ""
    se = next((x for x in state()["series"] if x["id"] == ser["id"]), None)
    n = ser.get("part")
    lines = [f"# SERIES: this video is PART {n} of a series (the Series Creator opened it because the earlier part performed well)",
             f"Connection note: {ser.get('note', '')}",
             f"- Title must contain \"Part {n}\". Hook works for a NEW viewer; at most one short recap line of the earlier part.",
             "- Deliver what the earlier part promised and teach something NEW (new takeaway, new example, new numbers).",
             "- You MAY reuse the earlier part's characters (same name and look); show how they changed.",
             "- Never copy sentences, the hook or the title shape of the earlier part. Use a different hook_type and structure.",
             f"- CTA: if a Part {n + 1} would make sense, `follow_for_part_2` is allowed; otherwise point back to the earlier part.",
             "", "## Earlier part(s)", _part_dossier(se) if se else "(series registry not found)"]
    return "\n".join(lines)


def series_names(date: str, slot: int) -> set[str]:
    """Nomes de personagens das partes anteriores da mesma série (o Roteirista pode reutilizar)."""
    sid = series_of(date, slot) or ((topic_for(date, slot) or {}).get("series") or {}).get("id")
    if not sid:
        return set()
    out = set()
    for se in state()["series"]:
        if se["id"] != sid:
            continue
        for p in se["parts"]:
            if p.get("date") and (p["date"], p["slot"]) != (date, slot):
                for c in (script_for(p["date"], p["slot"]) or {}).get("characters", []):
                    out.add(c["name"].split(",")[0].strip().lower())
    return out


def cmd_status() -> None:
    s = state()
    if not s["series"]:
        print("nenhuma série ainda (esperando um vídeo ir bem)")
    for se in s["series"]:
        print(f"{se['id']}: {se['title']}")
        for p in sorted(se["parts"], key=lambda p: p["part"]):
            where = f"{p['date']} vídeo {p['slot']}" if p.get("date") else "-"
            print(f"  Parte {p['part']}: {p['state']:<12} {where}  {p.get('title') or (p.get('brief') or {}).get('working_title') or ''}")
    print(f"régua: {RATIO_HIT}x a mediana do canal em 24 h (mín. {MIN_VIEWS} views; {MIN_VIEWS_NO_BASE} sem mediana); "
          f"máx. {MAX_OPEN} sequências abertas, {MAX_NEW_PER_DAY} nova/dia, até a Parte {MAX_PARTS}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["run", "scan", "context", "add-brief", "place", "status", "writer-brief"])
    ap.add_argument("file", nargs="?")
    ap.add_argument("--date")
    ap.add_argument("--slot", type=int)
    a = ap.parse_args()
    if a.cmd == "run":
        cmd_scan(); cmd_place(); cmd_status()
        if any(p["state"] == "needs_brief" for se in state()["series"] for p in se["parts"]):
            print("\nBRIEF NEEDED: follow criador-de-series/SERIES.md (python series.py context)")
    elif a.cmd == "scan":
        cmd_scan()
    elif a.cmd == "context":
        cmd_context()
    elif a.cmd == "add-brief":
        cmd_add_brief(a.file)
    elif a.cmd == "place":
        cmd_place()
    elif a.cmd == "status":
        cmd_status()
    elif a.cmd == "writer-brief":
        print(writer_brief(a.date, a.slot))


if __name__ == "__main__":
    main()
