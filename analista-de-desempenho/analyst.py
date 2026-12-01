"""Analista de Desempenho (agente 7): mede os vídeos postados e diz aos outros agentes o que funcionou.

  python analyst.py run [--date D]          coleta métricas, analisa, grava data/learnings.json + relatório
  python analyst.py context [--date D]      dossiê completo para a sessão do Claude escrever notas (ANALYST.md)
  python analyst.py add-insights FILE [--date D]  valida e grava as notas da sessão (entram no learnings.json)
  python analyst.py brief --for scriptwriter|seo_king|trend_hunter|video_creator   texto que cada agente lê
  python analyst.py lookup DIMENSAO [VALOR]    como foi cada valor (ex.: lookup hook_type contrarian)
  python analyst.py video CHAVE              análise de um vídeo (ex.: 2026-12-01/slot-2/youtube)
  python analyst.py status
  python analyst.py simulate [--n 80]        testa a análise com dados falsos de efeito conhecido (não grava nada)
"""
from __future__ import annotations
import argparse
import json
import math
import random
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import settings as S  # noqa: E402
import collect as COL  # noqa: E402
import features as F  # noqa: E402
import analysis as A  # noqa: E402
import learnings as L  # noqa: E402

UTC = timezone.utc


def today() -> str:
    return datetime.now(UTC).date().isoformat()


def _write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(obj if isinstance(obj, str) else json.dumps(obj, indent=1, default=str))
    tmp.replace(path)


def load_rows() -> list[dict]:
    return json.loads(S.DATASET.read_text()) if S.DATASET.exists() else []


def cmd_run(day: str) -> None:
    report: list[str] = []
    metrics = COL.collect(report)
    rows = F.build_dataset(COL.load_posts(), metrics)
    _write(S.DATASET, rows)
    out = L.build(rows)
    _write(S.LEARNINGS, out)
    _write(S.REPORTS / f"{day}.md", L.report_pt(out, day, rows))
    report.append(f"learnings: status {out['status']}, vídeos medidos {out['videos_measured'] or 0} "
                  f"-> {S.LEARNINGS}")
    if out.get("not_distributed"):
        report.append("AVISAR O PUBLICADOR: TikTok com 0 views após 48 h (investigar Zernio): "
                      + ", ".join(out["not_distributed"]))
    for agent, a in out["agents"].items():
        report.append(f"  {agent}: " + " | ".join(a["headline"][:3]))
    print("\n".join(report))


def cmd_context(day: str) -> None:
    rows = load_rows()
    if not S.LEARNINGS.exists():
        sys.exit("Run `python analyst.py run` first.")
    Lj = json.loads(S.LEARNINGS.read_text())
    print((S.HERE / "ANALYST.md").read_text().split("## Rules")[1] if (S.HERE / "ANALYST.md").exists() else "")
    print(f"\n# DOSSIER {day}  status={Lj['status']}  measured={Lj['videos_measured']}\n")
    measured = sorted([r for r in rows if r["outcomes"].get("perf") is not None],
                      key=lambda r: r["outcomes"]["perf"], reverse=True)
    if not measured:
        print("No measured videos yet: nothing to analyze. Do not write insights today.")
        return
    print("## Every measured video (best first)\n")
    for r in measured[:40]:
        o, f = r["outcomes"], r["features"]
        print(f"- {r['key']} | perf {(math.exp(o['perf']) - 1) * 100:+.0f}% | views24h {o.get('views_24h') and round(o['views_24h'])}"
              f" | apv {o.get('apv')} | hook3s {o.get('hook_hold')} | engaged {o.get('engaged_rate')} | eng/1k "
              f"{o.get('eng_per_1k')} | subs/1k {o.get('subs_per_1k')} | search {o.get('search_share')}")
        print(f"    title: {r['meta']['title']!r} | hook: {r['meta']['hook']!r}")
        print(f"    {f.get('hook_type')} / {f.get('structure')} / cta {f.get('cta_type')} / {f.get('length')} / "
              f"topic {f.get('topic_category')} / tags {','.join(f.get('hashtags') or [])} / {f.get('hour_block')}")
        for m in A.drop_moments(r, 2):
            print(f"    drop @{m['t']}s ({m['section']}) -{m['loss_pts']} pts: \"{m['words']}\"")
    print("\n## Statistical learnings per agent (already computed; your notes go ON TOP of these)\n")
    for agent in S.AGENTS:
        print(f"### {agent}\n{L.brief(agent)}\n")
    best, worst = measured[0], measured[-1]
    for lab, r in (("BEST", best), ("WORST", worst)):
        print(f"## {lab} video full narration: {r['key']}")
        for b in r["meta"]["beats"]:
            print(f"  [{b['section']} {b['start']}-{b['end']}s] {b['voiceover']}")
    print(f"\nWrite drafts/{day}-insights.json and run `python analyst.py add-insights drafts/{day}-insights.json`.")


PT_WORDS = re.compile(r"\b(não|você|vídeo|para|também|então|muito|mais|está|são|porque|quando)\b", re.I)


def cmd_add_insights(path: str, day: str) -> None:
    raw = json.loads(Path(path).read_text())
    items = raw.get("insights", raw if isinstance(raw, list) else [])
    keys = {r["key"] for r in load_rows()}
    problems, good = [], []
    for i, it in enumerate(items):
        p = []
        if it.get("for") not in S.AGENTS:
            p.append(f"'for' must be one of {S.AGENTS}")
        for fld in ("insight", "action"):
            if len((it.get(fld) or "").split()) < 6:
                p.append(f"'{fld}' too short (min 6 words)")
            if PT_WORDS.search(it.get(fld) or ""):
                p.append(f"'{fld}' must be English (agents read it)")
        ev = it.get("evidence") or []
        if not ev or any(e not in keys for e in ev):
            p.append(f"evidence must list existing video keys (bad: {[e for e in ev if e not in keys] or 'empty'})")
        if it.get("confidence") not in ("low", "medium", "high"):
            p.append("confidence must be low|medium|high")
        if it.get("confidence") == "high" and len(ev) < 3:
            p.append("high confidence needs 3+ videos of evidence")
        if p:
            problems.append(f"insight {i + 1}: " + "; ".join(p))
        else:
            good.append({**it, "date": day})
    per = {a: sum(1 for g in good if g["for"] == a) for a in S.AGENTS}
    if any(v > 6 for v in per.values()):
        problems.append(f"max 6 insights per agent per day ({per})")
    if problems:
        print("REJECTED\n" + "\n".join(problems)); sys.exit(1)
    old = [x for x in L._load_insights() if x.get("date") != day]
    _write(S.INSIGHTS, old + good)
    Lj = L.build(load_rows())
    _write(S.LEARNINGS, Lj)
    _write(S.REPORTS / f"{day}.md", L.report_pt(Lj, day, load_rows()))
    print(f"OK: {len(good)} insights saved {per}; learnings.json updated")


def cmd_lookup(dim: str, val: str | None) -> None:
    rows = load_rows()
    res = [e for o in S.OUTCOMES for e in A.effects(rows, o) if e["dimension"] == dim and (val is None or e["value"] == val)]
    if not res:
        vals = sorted({str(r["features"].get(dim)) for r in rows})
        print(json.dumps({"dimension": dim, "value": val, "result": "not enough data",
                          "videos_with_values": vals}, indent=1)); return
    print(json.dumps([{k: e[k] for k in ("value", "outcome", "effect", "prob_positive", "n", "raw_mean",
                                         "raw_mean_others", "verdict")} | {"text": L._finding_text(e)} for e in res],
                     indent=1))


def cmd_video(key: str) -> None:
    r = next((r for r in load_rows() if r["key"] == key), None)
    if not r:
        sys.exit(f"unknown video {key}")
    print(json.dumps({"key": key, "title": r["meta"]["title"], "hook": r["meta"]["hook"], "features": r["features"],
                      "outcomes": r["outcomes"], "drop_moments": A.drop_moments(r, 5)}, indent=1, default=str))


def cmd_status() -> None:
    if not S.LEARNINGS.exists():
        print("ainda não rodou"); return
    Lj = json.loads(S.LEARNINGS.read_text())
    print(f"gerado {Lj['generated_at'][:16]} status {Lj['status']} medidos {Lj['videos_measured']} "
          f"publicados {Lj['videos_published']}")
    for a, x in Lj["agents"].items():
        print(f"- {a}: " + " | ".join(x["headline"]))


# ---------------------------------------------------------------------------------------- simulação
HIDDEN = {("hook_type", "shocking_number"): 0.35, ("hook_type", "pov"): -0.30, ("cta_type", "comment_prompt"): 0.20,
          ("title_has_number", "True"): 0.20, ("topic_category", "crypto"): -0.35, ("length", "88s+"): -0.25,
          ("hashtag", "sidehustle"): 0.20}


def fake_rows(n: int, seed: int = 3) -> list[dict]:
    rng = random.Random(seed)
    hooks = ["contrarian", "shocking_number", "direct_question", "story_cold_open", "pov", "secret_reveal"]
    structs = ["problem_agitate_solve", "story_lesson", "myth_bust", "listicle_countdown", "case_study"]
    ctas = ["follow", "comment_prompt", "save_for_later", "none"]
    cats = ["investing", "side_hustle", "crypto", "business_story", "saving_budgeting"]
    rows = []
    for i in range(n):
        f = {"hook_type": rng.choice(hooks), "structure": rng.choice(structs), "cta_type": rng.choice(ctas),
             "length": rng.choice(["65-71s", "72-79s", "80-87s", "88s+"]), "topic_category": rng.choice(cats),
             "title_has_number": rng.random() < 0.5, "hour_block": rng.choice(["11-14h", "19-23h"]),
             "hashtags": rng.sample(["money", "sidehustle", "investing", "finance", "business"], 3)}
        mu = sum(v for (k, val), v in HIDDEN.items() if (k == "hashtag" and val in f["hashtags"]) or str(f.get(k)) == val)
        perf = mu + rng.gauss(0, 0.6)
        apv = 70 + 20 * mu + rng.gauss(0, 8)
        rows.append({"key": f"sim/{i}", "date": "2027-01-01", "platform": "youtube", "features": f,
                     "meta": {"title": f"sim {i}", "hook": "", "beats": [], "words": [], "duration_sec": 75,
                              "trend_score_raw": None},
                     "outcomes": {"perf": perf, "apv": apv, "views_24h": math.exp(6 + perf)}, "curve": None})
    return rows


def cmd_simulate(n: int, seeds: int = 5) -> None:
    """Efeito real de cada valor = efeito escondido menos a média da sua dimensão (é o que 'vs o resto' mede)."""
    tot_hit = tot_false = tot_judged = 0
    for seed in range(seeds):
        rows = fake_rows(n, seed)
        effs = A.effects(rows, "perf", seed=seed)
        dims = {}
        for r in rows:
            for k, v in r["features"].items():
                for x in (v if k == "hashtags" else [v]):
                    dims.setdefault("hashtag" if k == "hashtags" else k, set()).add(str(x))
        def rel(k, v):
            vals = dims.get(k, {v})
            if k == "hashtag":
                return HIDDEN.get((k, v), 0)
            m = sum(HIDDEN.get((k, x), 0) for x in vals) / len(vals)
            return HIDDEN.get((k, v), 0) - m
        for e in effs:
            t = rel(e["dimension"], e["value"])
            if e["verdict"] == "testing":
                continue
            tot_judged += 1
            right = (t > 0.08 and e["verdict"] == "works") or (t < -0.08 and e["verdict"] == "fails")
            tot_hit += right
            tot_false += not right
            if seed == 0:
                print(f"  {e['dimension']}={e['value']}: real {t:+.2f} achado {e['effect']:+.2f} "
                      f"p+={e['prob_positive']:.2f} {e['verdict']} {'ok' if right else 'ERRADO'}")
        found = sum(1 for (k, v), x in HIDDEN.items()
                    if any(e["dimension"] == k and e["value"] == v and e["verdict"] != "testing" for e in effs))
        print(f"seed {seed}: {found}/{len(HIDDEN)} efeitos escondidos detectados")
    print(f"{n} vídeos x {seeds} sorteios: {tot_judged} veredictos, {tot_hit} certos, {tot_false} errados "
          f"({100 * tot_false / max(1, tot_judged):.0f}%)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "context"):
        p = sub.add_parser(name); p.add_argument("--date", default=today())
    p = sub.add_parser("add-insights"); p.add_argument("file"); p.add_argument("--date", default=today())
    p = sub.add_parser("brief"); p.add_argument("--for", dest="agent", required=True, choices=S.AGENTS)
    p = sub.add_parser("lookup"); p.add_argument("dimension"); p.add_argument("value", nargs="?")
    p = sub.add_parser("video"); p.add_argument("key")
    sub.add_parser("status")
    p = sub.add_parser("simulate"); p.add_argument("--n", type=int, default=80)
    a = ap.parse_args()
    if a.cmd == "run":
        cmd_run(a.date)
    elif a.cmd == "context":
        cmd_context(a.date)
    elif a.cmd == "add-insights":
        cmd_add_insights(a.file, a.date)
    elif a.cmd == "brief":
        print(L.brief(a.agent) or "(no learnings file yet)")
    elif a.cmd == "lookup":
        cmd_lookup(a.dimension, a.value)
    elif a.cmd == "video":
        cmd_video(a.key)
    elif a.cmd == "status":
        cmd_status()
    elif a.cmd == "simulate":
        cmd_simulate(a.n)


if __name__ == "__main__":
    main()
