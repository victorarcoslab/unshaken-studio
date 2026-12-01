"""Rei do SEO (agente #5): título, descrição, tags e hashtags de cada vídeo para TikTok e YouTube Shorts.

Quem escreve é uma sessão do Claude na assinatura (sem API do Claude), seguindo SEO_KING.md.
Este arquivo só mostra o contexto, valida e salva.

    python seo_king.py status  --date D
    python seo_king.py context --date D [--slot N]   # regras + vídeo + tendências + o que evitar
    python seo_king.py check   --date D --slot N FILE
    python seo_king.py add     --date D --slot N FILE [--force]
    python seo_king.py auto    --date D [--slot N]   # plano B sem sessão (heurístico, needs_review)
    python seo_king.py export  --date D              # cópia legível .md
    python seo_king.py refresh --date D [--slot N]   # religa o pacote ao render atual (arquivo, status, duração);
                                                     # texto intocado. Para SEO escrito antes do render (buffer).
"""
from __future__ import annotations
import argparse, json, re, sys
from datetime import datetime, timezone
from pathlib import Path
from pydantic import ValidationError

import config as C
import inputs as I
import memory as M
from prompt import RULES
from schema import SeoDraft, SeoPackage, DailySeo
from validate import check as run_check


# Channel Auditor: every video carries a disclaimer, even when the script left it empty (canal estoico).
DEFAULT_DISCLAIMER = "For education and entertainment only."

def out_path(day: str) -> Path:
    return C.SEO_DIR / f"{day}.json"


def load_day(day: str) -> dict:
    p = out_path(day)
    if p.exists():
        return json.loads(p.read_text())
    return DailySeo(date=day, generated_at="", items=[]).model_dump()


def save_day(d: dict) -> None:
    d["generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    d["items"].sort(key=lambda x: x["slot"])
    DailySeo(**d)
    C.SEO_DIR.mkdir(parents=True, exist_ok=True)
    out_path(d["date"]).write_text(json.dumps(d, indent=2, ensure_ascii=False))


def slots_available(day: str) -> list[int]:
    return sorted(s["slot"] for s in I.scripts_of(day))


def _mem_view(pkg: dict) -> dict:
    return {"date": pkg["date"], "slot": pkg["slot"], "yt_title": pkg["youtube"]["title"],
            "cover_text": pkg["tiktok"]["cover_text"], "primary_keyword": pkg["primary_keyword"]}


def _others_today(day: str, slot: int) -> list[dict]:
    return [_mem_view(p) for p in load_day(day)["items"] if p["slot"] != slot]


def analyst_brief() -> str:
    """Aprendizados do Analista de Desempenho (agente 7). Nunca falha."""
    import subprocess
    script = C.AGENTS / "analista-de-desempenho" / "analyst.py"
    try:
        r = subprocess.run([sys.executable, str(script), "brief", "--for", "seo_king"], capture_output=True,
                           text=True, timeout=60, cwd=str(script.parent))
        return r.stdout.strip() or "(no learnings yet)"
    except Exception as e:  # noqa: BLE001
        return f"(Performance Analyst unavailable: {e.__class__.__name__})"


# ---------------- context ----------------
def cmd_context(a):
    done = {p["slot"] for p in load_day(a.date)["items"]}
    avail = slots_available(a.date)
    if not avail:
        sys.exit(f"No scripts for {a.date}: run the Scriptwriter first.")
    slot = a.slot or next((s for s in avail if s not in done), None)
    if slot is None:
        print(f"All {len(avail)} slots of {a.date} already have SEO. Run `export`.")
        return
    s = I.script_for(a.date, slot) or {}
    t = I.topic_for(a.date, slot) or {}
    v = I.video_for(a.date, slot) or {}
    n = I.narration_for(a.date, slot) or {}
    text, src = I.transcript(a.date, slot)
    shots = I.shots_for(a.date, slot)
    print(RULES)
    mm = I.narration_mismatch(a.date, slot)
    if mm:
        print(f"\n!!! WARNING: {mm}. The video says what the NARRATION says: write SEO for the narration, and the "
              "package will be saved as needs_review. Tell the Narrator/Video Creator in your report.\n")
    print(f"\n# PUBLISH DATE: {a.date} (written ~3 days ahead: no 'today/this week'; trend data below may be days old, "
          "so prefer evergreen search phrases unless the date itself is the hook)")
    print(f"\n# Video: {a.date} slot {slot}  (done today: {sorted(done) or 'none'}; slots: {avail})\n")
    print(f"- Script title: {s.get('title')}\n- Hook type / structure: {s.get('hook_type')} / {s.get('structure')}")
    dur = v.get("duration_sec") or n.get("duration_sec") or s.get("est_duration_sec")
    print(f"- Duration: {dur} s   Video status: {v.get('status', 'not_rendered')}   Transcript source: {src}")
    print(f"- Disclaimer (must keep): {s.get('disclaimer') or DEFAULT_DISCLAIMER}")
    print(f"- CTA in the video: {(s.get('cta') or {}).get('type')} — {(s.get('cta') or {}).get('text')}")
    print(f"- Scriptwriter's caption: {s.get('caption')}\n- Scriptwriter's hashtags: {s.get('hashtags')}")
    print(f"- Characters: {[c['name'] for c in s.get('characters', [])]}")
    print(f"- Fact checks flagged: {s.get('fact_checks')}")
    print("\n## Narration (what the viewer actually hears — the only source of truth)\n")
    if n.get("words"):
        w = n["words"]
        first3 = " ".join(x["text"] for x in w if x["start"] < 3.0)
        print(f"First 3 seconds: \"{first3}\"\n")
    print(text)
    on_screen = [b["on_screen_text"] for b in s.get("beats", []) if b.get("on_screen_text")]
    if on_screen:
        print(f"\nOn-screen text: {on_screen}")
    if shots:
        print("\n## What is on screen (shots)\n")
        for sh in shots[:40]:
            sc = (sh.get("scene") or "").strip() or "(scene not filled yet)"
            print(f"- {sh.get('start', 0):5.1f}s  {sc[:140]}")
    elif s.get("beats"):
        print("\n## Visual plan (script beats)\n")
        for b in s["beats"]:
            print(f"- [{b['section']}] {b['visual'][:160]}")
    print("\n## Trend Hunter: this topic\n")
    for k in ("working_title", "angle", "why_now", "hashtags", "risk_flags"):
        if t.get(k):
            print(f"- {k}: {t[k]}")
    print("\n## Trending hashtags today (Trend Hunter score; platforms)\n")
    print(", ".join(f"#{h['tag']} {h['score']:.0f} {'/'.join(h.get('platforms', []))}"
                    for h in I.top_hashtags(a.date)[:25]) or "(none)")
    comp = I.competitor_titles(a.date, slot)
    if comp:
        print("\n## Trending titles on the same subject (learn the pattern, never copy)\n")
        for c in comp:
            print(f"- [{c['platform']}] {c['title']}  — {c['views']} views, {c['views_per_hour']}/h")
    print("\n## Already used (do not repeat)\n")
    for p in _others_today(a.date, slot):
        print(f"- today slot {p['slot']}: \"{p['yt_title']}\" | cover \"{p['cover_text']}\" | kw {p['primary_keyword']}")
    for e in M.recent(a.date, (a.date, slot))[-30:]:
        if e["date"] != a.date:
            print(f"- {e['date']} slot {e['slot']}: \"{e['yt_title']}\" | cover \"{e['cover_text']}\" | kw {e['primary_keyword']}")
    fb = C.AGENTS / "qualidade" / "data" / "feedback" / "seo.jsonl"
    if fb.exists():
        lines = [l for l in fb.read_text().splitlines() if l.strip()][-5:]
        if lines:
            print("\n## Quality Agent: latest orders sent back to you (fix the pattern, not just the item)\n")
            for l in lines:
                print("- " + l[:400])
    print("\n## Performance Analyst: what worked on our channel\n")
    print(analyst_brief())
    print(f"\nWrite the JSON to drafts/{a.date}-slot{slot}.json, then: "
          f"python seo_king.py check --date {a.date} --slot {slot} drafts/{a.date}-slot{slot}.json")


# ---------------- check / add ----------------
def _evaluate(day: str, slot: int, raw: dict):
    try:
        d = SeoDraft(**raw).model_dump()
    except ValidationError as e:
        return None, [f"schema: {x['loc']}: {x['msg']}" for x in e.errors()], [], {}
    s = I.script_for(day, slot)
    if not s:
        return d, [f"no script for slot {slot} on {day}"], [], {}
    text, _ = I.transcript(day, slot)
    mm = I.narration_mismatch(day, slot)
    d["_date"] = day
    E, W, m = run_check(d, approved=I.approved_text(day, slot), transcript=text,
                        disclaimer=(s.get("disclaimer") or DEFAULT_DISCLAIMER), past=M.recent(day, (day, slot)),
                        today_others=_others_today(day, slot))
    d.pop("_date", None)
    if mm:
        W.insert(0, "BLOCKS POSTING: " + mm + ". Saved as needs_review until the audio/video is fixed.")
    return d, E, W, m


def _report(E, W, m):
    for w in W:
        print("  warning:", w)
    for e in E:
        print("  ERROR:", e)
    print("  metrics:", m)
    print("REJECTED" if E else "OK")


def cmd_check(a):
    d, E, W, m = _evaluate(a.date, a.slot, json.loads(Path(a.file).read_text()))
    _report(E, W, m)
    sys.exit(1 if E else 0)


def _package(day: str, slot: int, d: dict, E, W, m, method: str, force: bool) -> dict:
    s = I.script_for(day, slot) or {}
    v = I.video_for(day, slot) or {}
    mm = I.narration_mismatch(day, slot)
    notes = (E if force else []) + ([mm] if mm else []) + (
        ["heuristic fallback, written without a session"] if method == "heuristic" else [])
    pkg = SeoPackage(**d, slot=slot, date=day, video_title_from_script=s.get("title", ""),
                     video_file=str(C.VIDEOS_DIR / day / v["video"]) if v.get("video") else None,
                     video_status=v.get("status", "not_rendered"),
                     duration_sec=v.get("duration_sec") or s.get("est_duration_sec"),
                     disclaimer=(s.get("disclaimer") or DEFAULT_DISCLAIMER), method=method,
                     status="needs_review" if notes else "ready",
                     review_notes=notes,
                     checks={"warnings": W, **m}).model_dump()
    return pkg


def _store(pkg: dict) -> None:
    day = load_day(pkg["date"])
    day["items"] = [p for p in day["items"] if p["slot"] != pkg["slot"]] + [pkg]
    save_day(day)
    M.remember(pkg)


def cmd_add(a):
    d, E, W, m = _evaluate(a.date, a.slot, json.loads(Path(a.file).read_text()))
    _report(E, W, m)
    if d is None or (E and not a.force):
        sys.exit("Not saved. Fix the errors (or --force after 3 failed rounds).")
    _store(_package(a.date, a.slot, d, E, W, m, "session", a.force))
    print(f"saved slot {a.slot} -> {out_path(a.date)}")


# ---------------- plano B sem sessão ----------------
def heuristic_draft(day: str, slot: int) -> dict:
    s = I.script_for(day, slot)
    t = I.topic_for(day, slot) or {}
    tags = [h.lower() for h in (s.get("hashtags") or t.get("hashtags") or ["stoicism"])]
    pk = tags[0] if tags else "stoicism"
    pk = re.sub(r"(?<=[a-z])(mindset|discipline|control|improvement|growth|lessons|advice|philosophy)", r" \1", pk).strip()
    disc = (s.get("disclaimer") or DEFAULT_DISCLAIMER)
    first = f"{s['caption'].split('.')[0]}. {pk.capitalize()} explained in one minute."
    trending = {h["tag"] for h in I.top_hashtags(day)[:20]}
    tt_tags = (tags[:2] + [h for h in tags[2:] if h in trending][:2] + ["stoicism"])
    tt_tags = list(dict.fromkeys(tt_tags))[:5]
    while len(tt_tags) < 3:
        tt_tags.append(["stoic", "mindset", "selfimprovement"][len(tt_tags) % 3])
    text = I.approved_text(day, slot)
    return {
        "primary_keyword": pk,
        "secondary_keywords": [h for h in tags[1:5]],
        "youtube": {"title": s["title"][:C.YT_TITLE_MAX],
                    "description": "\n".join([first, s["caption"], "", disc, "",
                                              " ".join("#" + h for h in tags[:2]) + " #shorts"]).replace("\n\n\n", "\n\n"),
                    "tags": list(dict.fromkeys([pk] + [h for h in tags] + ["stoicism", "stoic mindset"]))[:12]},
        "tiktok": {"caption": f"{first}\n{disc}".strip(), "hashtags": tt_tags,
                   "cover_text": " ".join(s["title"].split()[:6])},
        "title_variants": [t.get("working_title") or s["title"], s["hook"][:90]],
        "claims": [{"claim": s["title"], "evidence": s["hook"]}] if s["hook"] in text else [],
        "rationale": "Heuristic fallback: reuses the Scriptwriter's approved title and caption.",
    }


def cmd_auto(a):
    done = {p["slot"] for p in load_day(a.date)["items"]}
    for slot in ([a.slot] if a.slot else slots_available(a.date)):
        if slot in done and not a.slot:
            continue
        d, E, W, m = _evaluate(a.date, slot, heuristic_draft(a.date, slot))
        if d is None:
            print(f"slot {slot}: heuristic draft invalid: {E}")
            continue
        _store(_package(a.date, slot, d, E, W, m, "heuristic", True))
        print(f"slot {slot}: heuristic SEO saved ({len(E)} errors flagged for review)")


def cmd_status(a):
    avail = slots_available(a.date)
    items = {p["slot"]: p for p in load_day(a.date)["items"]}
    print(f"{a.date}: scripts {avail}; SEO done {sorted(items)}")
    for s in avail:
        p = items.get(s)
        print(f"  slot {s}: " + (f"{p['status']} ({p['method']}) \"{p['youtube']['title']}\"" if p else "TODO"))


def cmd_export(a):
    d = load_day(a.date)
    L = [f"# SEO — {a.date}\n"]
    for p in d["items"]:
        yt, tt = p["youtube"], p["tiktok"]
        L += [f"## Slot {p['slot']} — {p['status']}" + (f" ({'; '.join(p['review_notes'])})" if p["review_notes"] else ""),
              f"Vídeo: {p.get('video_file') or 'ainda não renderizado'} · palavra-chave: **{p['primary_keyword']}**\n",
              f"**YouTube — título:** {yt['title']}\n", "**Descrição:**\n", "```", yt["description"], "```",
              f"**Tags:** {', '.join(yt['tags'])}\n",
              f"**TikTok — capa:** {tt['cover_text']}\n", "**Legenda:**\n", "```",
              tt["caption"] + "\n" + " ".join("#" + h for h in tt["hashtags"]), "```",
              f"**Títulos alternativos:** {' | '.join(p['title_variants'])}\n",
              f"**Por quê:** {p['rationale']}\n"]
    out = C.SEO_DIR / f"{a.date}.md"
    out.write_text("\n".join(L))
    print(f"wrote {out}")


def cmd_refresh(a):
    """SEO é escrito ~3 dias antes, sobre a duração estimada; quando o vídeo fica pronto, só os metadados do render
    mudam. Religa o pacote ao MP4 atual. Não mexe em título/descrição/tags (o QA confere de novo o que é dito)."""
    day = load_day(a.date)
    changed = []
    for pkg in day["items"]:
        n = pkg["slot"]
        if a.slot and n != a.slot:
            continue
        v = I.video_for(a.date, n) or {}
        if v.get("status") not in ("ready", "needs_review") or not v.get("video"):
            print(f"slot {n}: sem vídeo pronto; nada a religar")
            continue
        mm = I.narration_mismatch(a.date, n)
        if mm:
            print(f"slot {n}: {mm} — precisa reescrever o SEO (SEO_KING.md), não só religar")
            continue
        new = {"video_file": str(C.VIDEOS_DIR / a.date / v["video"]), "video_status": v["status"],
               "duration_sec": v.get("duration_sec") or pkg.get("duration_sec")}
        if all(pkg.get(k) == x for k, x in new.items()):
            continue
        pkg.update(new)
        changed.append(n)
        print(f"slot {n}: religado ao render atual ({new['duration_sec']} s)")
    if changed:
        save_day(day)
        cmd_export(a)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    today = datetime.now(timezone.utc).date().isoformat()
    for name in ("status", "context", "check", "add", "auto", "export", "refresh"):
        p = sub.add_parser(name)
        p.add_argument("--date", default=today)
        p.add_argument("--slot", type=int, required=name in ("check", "add"))
        if name in ("check", "add"):
            p.add_argument("file")
        if name == "add":
            p.add_argument("--force", action="store_true")
    a = ap.parse_args()
    globals()[f"cmd_{a.cmd}"](a)


if __name__ == "__main__":
    main()
