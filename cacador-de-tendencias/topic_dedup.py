"""Anti-duplicate topics for the whole studio (the owner, 2026-11-28: never the same or a very similar topic).

Compares a candidate topic against EVERY topic ever chosen (all handoff dates, including the drawer days
ahead), every script ever written (roteirista/data/memory.json: title, topic_title) and every post
(publicador/data/posts.json titles). No time window: once covered, a topic is covered.

Similarity (no dependencies): content words with a crude stemmer and finance synonyms folded together,
  title score = max(Jaccard, overlap/min-size) of the title words
  topic score = IDF-weighted containment of title+angle+summary words (rare shared words such as
                "minimum payment" or "borrow ... stock" count a lot, common niche words count little)
A topic is REJECTED if title score >= TITLE_MAX or topic score >= TOPIC_MAX against any earlier item.
Calibrated 2026-11-28: real paraphrases scored 0.41-0.70, distinct topics <= 0.22.
The lexical check cannot catch every reworded idea: the session must still judge meaning itself.

  python topic_dedup.py check <topics.json> --date D   # same file you would pass to trend_hunter.py save
  python topic_dedup.py similar "some title or idea"    # top 5 closest past topics
  python topic_dedup.py audit                           # pairs already too close in the existing files
"""
from __future__ import annotations
import json, re, sys
from pathlib import Path

A = Path(__file__).resolve().parent.parent  # agentes/
TITLE_MAX = 0.5
TOPIC_MAX = 0.35
SAME_SERIES_TOPIC_MAX = 0.6   # Part N vs earlier parts of the SAME series (criador-de-series)

STOP = set("""a an the and or but if then so of to in on at for with by from as is are was were be been being it its
this that these those you your yours i me my we our they them their he she his her not no do does did have has had
will would can could should just than too very more most into out up down over about what which who whom how why
when where all any some each every there here also only own same such don gonna get got like really make makes
made one two three way ways thing things people actually even still never always nobody everyone something start
stop explain explainer show shows video viewer viewers story fictional real simple quick why's here's""".split())
SYN = {"millionaire": "rich", "millionaires": "rich", "wealthy": "rich", "wealth": "rich", "richer": "rich",
       "money": "cash", "dollars": "cash", "dollar": "cash", "income": "earn", "salary": "earn", "paycheck": "earn",
       "earnings": "earn", "earning": "earn", "business": "company", "businesses": "company", "startup": "company",
       "startups": "company", "firm": "company", "companies": "company", "invest": "investing", "investment": "investing",
       "investments": "investing", "investor": "investing", "investors": "investing", "stocks": "stock", "shares": "stock",
       "save": "saving", "savings": "saving", "saved": "saving", "debts": "debt", "loan": "debt", "loans": "debt",
       "credit": "debt", "spend": "spending", "spent": "spending", "buy": "spending", "buying": "spending",
       "founder": "entrepreneur", "founders": "entrepreneur", "entrepreneurs": "entrepreneur", "owner": "entrepreneur",
       "price": "pricing", "prices": "pricing", "sell": "sale", "sold": "sale", "selling": "sale", "sales": "sale"}


def stem(w: str) -> str:
    w = SYN.get(w, w)
    for suf in ("ing", "ies", "es", "ed", "s"):
        if len(w) > 4 and w.endswith(suf):
            w = w[: -len(suf)] + ("y" if suf == "ies" else "")
            break
    return SYN.get(w, w)


def words(text: str) -> set[str]:
    return {stem(w) for w in re.findall(r"[a-z0-9$%]+", (text or "").lower().replace("'", ""))
            if w not in STOP and len(w) > 2}


def jac(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


def title_score(a: str, b: str) -> float:
    x, y = words(a), words(b)
    if not x or not y:
        return 0.0
    over = len(x & y) / min(len(x), len(y)) if min(len(x), len(y)) >= 3 else 0.0
    return round(max(jac(x, y), over * 0.8), 3)


_IDF: dict | None = None


def _idf():
    global _IDF
    if _IDF is None:
        import math
        from collections import Counter
        docs = [words(i["text"]) for i in corpus() if i["src"] == "topic"]
        df = Counter(w for d in docs for w in d)
        n = len(docs)
        _IDF = {"n": n, "df": df, "f": lambda w: math.log((n + 1) / (df.get(w, 0) + 1)) + 1}
    return _IDF["f"]


def topic_score(a: str, b: str) -> float:
    x, y = words(a), words(b)
    if len(x) < 3 or len(y) < 3:
        return 0.0
    f = _idf()
    return round(sum(f(w) for w in x & y) / min(sum(f(w) for w in x), sum(f(w) for w in y)), 3)


def _load(p):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return None


def _series_map() -> dict:
    """(date, slot) -> series id, from the Series Creator registry (criador-de-series/data/series.json)."""
    out = {}
    for se in (_load(A / "criador-de-series/data/series.json") or {}).get("series", []):
        for p in se.get("parts", []):
            if p.get("date") and p.get("slot"):
                out[(p["date"], int(p["slot"]))] = se["id"]
    return out


def corpus(exclude_date: str | None = None) -> list[dict]:
    """Every past/planned topic: {src, date, slot, title, text, series}."""
    out = corpus_raw(exclude_date)
    sm = _series_map()
    for it in out:
        try:
            it["series"] = it.get("series") or sm.get((it["date"], int(it["slot"])))
        except Exception:
            it.setdefault("series", None)
    return out


def corpus_raw(exclude_date: str | None = None) -> list[dict]:
    out = []
    for f in sorted((A / "cacador-de-tendencias/data/handoff").glob("*.json")):
        d = f.stem
        if d == exclude_date:
            continue
        for t in (_load(f) or {}).get("topics", []):
            out.append({"src": "topic", "date": d, "slot": t.get("slot"), "title": t.get("working_title", ""),
                        "text": " ".join([t.get("working_title", ""), t.get("angle", ""), t.get("summary", "")]),
                        "series": (t.get("series") or {}).get("id")})
    for m in _load(A / "roteirista/data/memory.json") or []:
        if m.get("date") == exclude_date:
            continue
        out.append({"src": "script", "date": m.get("date"), "slot": m.get("slot"), "title": m.get("title", ""),
                    "text": " ".join([m.get("title", ""), m.get("topic_title", "")])})
    for p in _load(A / "publicador/data/posts.json") or []:
        if p.get("date") == exclude_date or not p.get("title"):
            continue
        out.append({"src": "post", "date": p.get("date"), "slot": p.get("slot"), "title": p["title"], "text": p["title"]})
    return out


def score(title: str, text: str, item: dict) -> tuple[float, float]:
    # scripts/posts only carry a title, so they are compared by title; full topics also by meaning words
    return title_score(title, item["title"]), (topic_score(text, item["text"]) if item["src"] == "topic" else 0.0)


def problems_for(topics: list[dict], date: str | None) -> list[str]:
    past = corpus(date)
    errs = []
    seen = []
    for t in topics:
        title = t.get("working_title", "")
        text = " ".join([title, t.get("angle", ""), t.get("summary", "")])
        sid = (t.get("series") or {}).get("id")
        for it in past + seen:
            if sid and it.get("series") == sid:
                # explicit series part (Series Creator): same subject allowed, same angle is not
                if it["src"] == "topic" and topic_score(text, it["text"]) >= SAME_SERIES_TOPIC_MAX:
                    errs.append(f'slot {t.get("slot")}: "{title}" repeats the earlier part ({it["date"]} slot {it["slot"]} '
                                f'"{it["title"]}"). A new part must cover new ground, not retell it.')
                    break
                continue
            ts, xs = score(title, text, it)
            if ts >= TITLE_MAX or xs >= TOPIC_MAX:
                where = f'{it["src"]} {it["date"]} slot {it["slot"]}'
                errs.append(f'slot {t.get("slot")}: "{title}" is too close to {where} "{it["title"]}" '
                            f"(title {ts}, topic {xs}). Pick a genuinely different subject, not a reworded one.")
                break
        seen.append({"src": "topic", "date": date or "this file", "slot": t.get("slot"), "title": title, "text": text,
                     "series": sid})
    return errs


def main():
    a = sys.argv[1:]
    if a[:1] == ["check"]:
        date = a[a.index("--date") + 1] if "--date" in a else None
        topics = json.loads(Path(a[1]).read_text()).get("topics", [])
        errs = problems_for(topics, date)
        print("OK: no duplicate topics" if not errs else "REJECTED:\n- " + "\n- ".join(errs))
        sys.exit(1 if errs else 0)
    if a[:1] == ["similar"]:
        q = " ".join(a[1:])
        rows = sorted(((max(score(q, q, it)), it) for it in corpus()), key=lambda r: -r[0])[:5]
        for s, it in rows:
            print(f'{s:.2f}  {it["src"]:<6} {it["date"]} slot {it["slot"]}: {it["title"]}')
        return
    if a[:1] == ["audit"]:
        items = [i for i in corpus() if i["src"] == "topic"]
        for i, x in enumerate(items):
            for y in items[i + 1:]:
                ts, xs = title_score(x["title"], y["title"]), topic_score(x["text"], y["text"])
                if ts >= TITLE_MAX * 0.8 or xs >= TOPIC_MAX * 0.8:
                    print(f'{ts:.2f}/{xs:.2f}  {x["date"]}#{x["slot"]} "{x["title"]}"  ~  {y["date"]}#{y["slot"]} "{y["title"]}"')
        return
    print(__doc__)


if __name__ == "__main__":
    main()
