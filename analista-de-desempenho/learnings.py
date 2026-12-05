"""Monta data/learnings.json (para os agentes, em inglês) e o relatório para o the owner (em português)."""
from __future__ import annotations
import json
import math
import statistics
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import settings as S
import analysis as A

UTC = timezone.utc
SCHEMA_VERSION = "1.0"

AGENT_DIMS = defaultdict(list)
for d, o in A.OWNER.items():
    AGENT_DIMS[o].append(d)

def _team_methods() -> list:
    """Regras de método que valem para todo o time (não dependem de medição), ex.: retenção 2026-12-05."""
    try:
        import sys
        from pathlib import Path
        sys.path.append(str(Path(__file__).resolve().parent.parent))
        import retencao
        return [retencao.LEARNING]
    except Exception:
        return []


TEAM_METHODS = _team_methods()
HOW_TO_USE = (
    "Read this before choosing. 'prefer' = measured to work on our channel (effect after controlling for every other "
    "choice, 95%+ sure). 'avoid' = measured to hurt. 'explore' = not enough videos yet: keep testing these on purpose "
    "(about 1 in 5 videos should try something from explore). Never copy a past winner word for word; keep the "
    "pattern, change the content. Learnings never override the office rules (English, 60-90s, truthful).")


def _load_insights() -> list[dict]:
    return json.loads(S.INSIGHTS.read_text()) if S.INSIGHTS.exists() else []


def _ex(r: dict) -> dict:
    o = r["outcomes"]
    return {"key": r["key"], "platform": r["platform"], "title": r["meta"]["title"], "hook": r["meta"]["hook"],
            "hook_type": r["features"].get("hook_type"), "structure": r["features"].get("structure"),
            "topic_category": r["features"].get("topic_category"),
            "views_24h": round(o["views_24h"]) if o.get("views_24h") is not None else None,
            "perf_vs_baseline": f"{(math.exp(o['perf']) - 1) * 100:+.0f}%" if o.get("perf") is not None else None,
            "apv": o.get("apv"), "hook_hold": o.get("hook_hold")}


def _finding_text(e: dict) -> str:
    return (f"{e['dimension']}={e['value']}: {A.pretty_effect(e)} vs the rest "
            f"({e['n']} videos, {min(99, round(100 * (e['prob_positive'] if e['effect'] > 0 else 1 - e['prob_positive'])))}% sure)")


def build(rows: list[dict], now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    cutoff = (now - timedelta(days=S.WINDOW_DAYS)).date().isoformat()
    rows = [r for r in rows if r["date"] >= cutoff]
    measured = [r for r in rows if r["outcomes"].get("perf") is not None and not r.get("excluded")]
    n_by_plat = defaultdict(int)
    for r in measured:
        n_by_plat[r["platform"]] += 1
    status = "no_data" if not measured else ("early" if len(measured) < 15 else "ok")
    all_eff = {o: A.effects(rows, o) for o in S.OUTCOMES}
    out = {"schema_version": SCHEMA_VERSION, "agent": "performance_analyst", "generated_at": now.isoformat(),
           "status": status, "videos_measured": dict(n_by_plat), "videos_published": len(rows),
           "not_distributed": [r["key"] for r in rows if r.get("excluded") == "not_distributed"],
           "awaiting_sync": [r["key"] for r in rows if r.get("excluded") == "awaiting_sync"],
           "window_days": S.WINDOW_DAYS, "how_to_use": HOW_TO_USE, "team_methods": TEAM_METHODS,
           "outcomes_explained": S.OUTCOMES, "agents": {}}
    ranked = sorted(measured, key=lambda r: r["outcomes"]["perf"], reverse=True)
    out["top_videos"] = [_ex(r) for r in ranked[:5]]
    out["bottom_videos"] = [_ex(r) for r in ranked[-5:][::-1]] if len(ranked) > 5 else []
    insights = _load_insights()
    recent_ins = [i for i in insights if i.get("date", "") >= (now - timedelta(days=30)).date().isoformat()]
    for agent in S.AGENTS:
        dims = AGENT_DIMS[agent] + (["hour_block"] if agent == "video_creator" else [])
        effs = [e for o in S.AGENT_OUTCOMES[agent] for e in all_eff.get(o, []) if e["dimension"] in AGENT_DIMS[agent]]
        by_val = defaultdict(list)
        for e in effs:
            by_val[(e["dimension"], e["value"])].append(e)
        prefer, avoid, tradeoffs = defaultdict(list), defaultdict(list), []
        for (d, v), es in by_val.items():
            w = [e for e in es if e["verdict"] == "works"]
            f = [e for e in es if e["verdict"] == "fails"]
            perf = next((e["verdict"] for e in es if e["outcome"] == "perf"), "testing")
            # views (perf) é o que paga: decide sozinho; os outros resultados decidem quando perf ainda é incerto
            if perf == "works" or (perf == "testing" and w and not f):
                prefer[d].append(v)
            elif perf == "fails" or (perf == "testing" and f and not w):
                avoid[d].append(v)
            if w and f:
                tradeoffs.append(f"{d}={v}: helps {', '.join(e['outcome'] for e in w)} but hurts "
                                 f"{', '.join(e['outcome'] for e in f)}")
        sure = [e for e in effs if e["verdict"] != "testing"]
        sure.sort(key=lambda e: (S.AGENT_OUTCOMES[agent].index(e["outcome"]), -abs(e["effect"])))
        lean = [e for e in effs if e["verdict"] == "testing" and e["n"] >= S.MIN_N
                and abs(e["prob_positive"] - 0.5) >= 0.3 and e["outcome"] == "perf"]
        lean.sort(key=lambda e: -abs(e["effect"]))
        a = {"prefer": dict(prefer), "avoid": dict(avoid), "tradeoffs": tradeoffs,
             "explore": A.explore_list(rows, [d for d in AGENT_DIMS[agent] if d not in ("primary_keyword",)]),
             "findings": [{**e, "text": _finding_text(e)} for e in sure[:15]],
             "leaning": [_finding_text(e) + " — not proven yet" for e in lean[:6]],
             "notes": [{k: i[k] for k in ("date", "insight", "action", "confidence", "evidence")}
                       for i in recent_ins if i["for"] == agent][-6:]}
        if agent == "scriptwriter":
            a["dropoff_by_section"] = A.section_dropoff(measured)
            drops = []
            for r in ranked:
                for m in A.drop_moments(r, 2):
                    drops.append({"video": r["key"], **m})
            a["biggest_drop_moments"] = sorted(drops, key=lambda x: -x["loss_pts"])[:8]
            hh = defaultdict(list)
            for r in measured:
                if r["outcomes"].get("hook_hold") is not None and r["features"].get("hook_type"):
                    hh[r["features"]["hook_type"]].append(r["outcomes"]["hook_hold"])
            a["hook_hold_by_type"] = {k: {"avg": round(statistics.mean(v), 3), "n": len(v)} for k, v in hh.items()}
        if agent == "seo_king":
            h = [e for e in all_eff.get("perf", []) if e["dimension"] == "hashtag"]
            a["hashtags_strong"] = [e["value"] for e in h if e["verdict"] == "works"]
            a["hashtags_weak"] = [e["value"] for e in h if e["verdict"] == "fails"]
            ss = [r["outcomes"]["search_share"] for r in measured if r["outcomes"].get("search_share") is not None]
            a["avg_search_share"] = round(statistics.mean(ss), 3) if ss else None
        if agent == "trend_hunter":
            cat = {e["value"]: e for e in all_eff.get("perf", []) if e["dimension"] == "topic_category"}
            a["category_weights"] = {k: round(min(1.3, max(0.75, math.exp(e["effect"]))), 2) if e["n"] >= S.MIN_N_VERDICT
                                     else 1.0 for k, e in cat.items()}
            pairs = [(float(r["meta"]["trend_score_raw"]), r["outcomes"]["perf"]) for r in measured
                     if r["meta"].get("trend_score_raw") is not None]
            a["trend_score_vs_views_spearman"] = A.spearman([p[0] for p in pairs], [p[1] for p in pairs])
        a["headline"] = headline(agent, a, status)
        out["agents"][agent] = a
    return out


def headline(agent: str, a: dict, status: str) -> list[str]:
    if status == "no_data":
        return ["No posted videos have been measured yet. Keep varying hook types, structures, CTAs, topics and "
                "title patterns on purpose so the analyst can learn what works."]
    lines = []
    if status == "early":
        lines.append("Early data (under 15 measured videos): treat everything as a hint, keep exploring.")
    for d, vs in a["prefer"].items():
        lines.append(f"Do more: {d} = {', '.join(vs)}")
    for d, vs in a["avoid"].items():
        lines.append(f"Do less: {d} = {', '.join(vs)}")
    lines += [f"Tradeoff: {t}" for t in a["tradeoffs"][:3]]
    if agent == "scriptwriter" and a.get("dropoff_by_section"):
        worst = max(a["dropoff_by_section"].items(), key=lambda kv: kv[1]["loss_per_sec_pts"])
        lines.append(f"Viewers leave fastest during '{worst[0]}' beats ({worst[1]['loss_per_sec_pts']} pts/s): "
                     "tighten those.")
    if agent == "trend_hunter" and a.get("trend_score_vs_views_spearman") is not None:
        rho = a["trend_score_vs_views_spearman"]
        lines.append(f"Your trend_score vs. our real views: Spearman {rho:+.2f} "
                     + ("(scores predict well)" if rho >= 0.3 else "(scores barely predict our results: weigh "
                        "category_weights and past winners more)"))
    if len(lines) <= (1 if status == "early" else 0):
        lines.append("No clear winner or loser yet; keep the variety.")
    return lines


def brief(agent: str) -> str:
    """Texto curto (inglês) que o agente imprime no seu context. Nunca falha."""
    try:
        L = json.loads(S.LEARNINGS.read_text())
    except Exception:  # noqa: BLE001
        return ""
    a = L.get("agents", {}).get(agent)
    if not a:
        return ""
    out = [f"# PERFORMANCE LEARNINGS (from the Performance Analyst, {L['generated_at'][:10]}, status {L['status']}, "
           f"measured: {L.get('videos_measured') or 0})", L["how_to_use"], ""]
    out += [f"- {x}" for x in a["headline"]]
    if a.get("findings"):
        out.append("\nMeasured effects:")
        out += [f"- {f['text']}" for f in a["findings"][:8]]
    if a.get("leaning"):
        out.append("\nLeaning (not proven):")
        out += [f"- {x}" for x in a["leaning"][:4]]
    if a.get("explore"):
        out.append("\nUnder-tested (try some on purpose): " + "; ".join(
            f"{d}: {', '.join(v[:6])}" for d, v in a["explore"].items() if v))
    for k in ("hook_hold_by_type", "dropoff_by_section", "category_weights", "hashtags_strong", "hashtags_weak"):
        if a.get(k):
            out.append(f"\n{k}: {json.dumps(a[k])}")
    if a.get("biggest_drop_moments"):
        out.append("\nWhere viewers left (video, second, words being said):")
        out += [f"- {m['video']} @{m['t']}s ({m['section']}, -{m['loss_pts']} pts): \"{m['words']}\""
                for m in a["biggest_drop_moments"][:5]]
    if a.get("notes"):
        out.append("\nAnalyst notes:")
        out += [f"- {n['insight']} -> {n['action']}" for n in a["notes"]]
    if L.get("top_videos") and agent in ("scriptwriter", "seo_king", "trend_hunter"):
        out.append("\nBest recent videos: " + " | ".join(f"\"{v['title']}\" ({v['perf_vs_baseline']})"
                                                        for v in L["top_videos"][:3]))
        if L.get("bottom_videos"):
            out.append("Weakest recent videos: " + " | ".join(f"\"{v['title']}\" ({v['perf_vs_baseline']})"
                                                             for v in L["bottom_videos"][:3]))
    return "\n".join(out)


PT = {"scriptwriter": "Roteirista", "seo_king": "Rei do SEO", "trend_hunter": "Caçador de Tendências",
      "video_creator": "Criador de Vídeos"}


PLAT = {"youtube": "YouTube Shorts", "tiktok": "TikTok"}


def _fmt(x, nd=0, pct=False):
    if x is None:
        return "–"
    return f"{100 * x:.{nd}f}%" if pct else f"{x:,.{nd}f}".replace(",", ".")


def report_pt(L: dict, day: str, rows: list[dict]) -> str:
    lines = [f"# Análise de desempenho — {day}", ""]
    if not rows:
        lines.append("Ainda não há vídeos publicados. Assim que o Publicador postar e medir (24 h), a análise começa "
                     "sozinha. Enquanto isso os agentes recebem a orientação de variar de propósito.")
        return "\n".join(lines)
    st = {"no_data": "nenhum vídeo com 24 h medidas ainda", "early": "poucos dados, tudo ainda é pista",
          "ok": "dados suficientes"}[L["status"]]
    lines.append(f"Vídeos medidos (24 h): {L['videos_measured'] or 0}. Situação: {st}.")
    for plat in ("youtube", "tiktok"):
        mine = sorted([r for r in rows if r["platform"] == plat], key=lambda r: (r["date"], r["slot"]))
        if not mine:
            continue
        lines += ["", f"## {PLAT[plat]} ({len(mine)} publicados)", ""]
        if plat == "youtube":
            lines.append("| vídeo | título | views 24h | vs. canal | % assistido | segura 3 s | likes/1k |")
            lines.append("|---|---|---|---|---|---|---|")
        else:
            lines.append("| vídeo | título | views 24h | vs. canal | assistido (s) | % assistido | até o fim | likes/1k |")
            lines.append("|---|---|---|---|---|---|---|---|")
        for r in mine:
            o = r["outcomes"]
            perf = f"{(math.exp(o['perf']) - 1) * 100:+.0f}%" if o.get("perf") is not None else (
                {"not_distributed": "0 views após 48 h", "awaiting_sync": "aguardando sincronização"}.get(
                    r.get("excluded"), "aguardando 24 h"))
            title = (r["meta"].get("title") or "")[:55].replace("|", "/")
            vid = f"{r['date'][5:]} s{r['slot']}"
            if plat == "youtube":
                lines.append(f"| {vid} | {title} | {_fmt(o.get('views_24h'))} | {perf} | {_fmt(o.get('apv'), 1)} | "
                             f"{_fmt(o.get('hook_hold'), 0, True)} | {_fmt(o.get('eng_per_1k'), 1)} |")
            else:
                lines.append(f"| {vid} | {title} | {_fmt(o.get('views_24h'))} | {perf} | {_fmt(o.get('avg_watch_s'), 1)} | "
                             f"{_fmt(o.get('apv'), 1)} | {_fmt(o.get('completion'), 1, True)} | {_fmt(o.get('eng_per_1k'), 1)} |")
        bad = [r for r in mine if r.get("excluded") == "not_distributed"]
        if bad:
            lines.append(f"\n{len(bad)} vídeo(s) continuam com 0 views depois de {S.ZERO_VIEWS_GRACE_H} h: ficam fora do "
                         "aprendizado e o Publicador foi avisado para investigar.")
    if L["status"] == "no_data":
        return "\n".join(lines)
    lines.append("\n## Melhores\n")
    lines += [f"- [{PLAT[v['platform']]}] {v['title']} — {v['views_24h']} views em 24 h ({v['perf_vs_baseline']} vs. média do canal), "
              f"gancho {v['hook_type']}" for v in L["top_videos"]]
    if L.get("bottom_videos"):
        lines.append("\n## Piores\n")
        lines += [f"- [{PLAT[v['platform']]}] {v['title']} — {v['views_24h']} views ({v['perf_vs_baseline']})"
                  for v in L["bottom_videos"]]
    for agent, a in L["agents"].items():
        lines.append(f"\n## O que vai para o {PT[agent]}\n")
        lines += [f"- {x}" for x in a["headline"]]
        lines += [f"- {f['text']}" for f in a["findings"][:5]]
        lines += [f"- Nota: {n['insight']} → {n['action']}" for n in a["notes"]]
    return "\n".join(lines)
