"""Ferramentas do Roteirista para uma sessão do Claude (sem API do Claude).

A sessão do Claude (Claude Code / sessão agendada na assinatura) é quem escreve.
Este arquivo só faz o que não precisa de IA: mostrar o contexto, contar palavras,
medir similaridade, salvar, e falar com o Caçador de Tendências.

    python cli.py context --date D                 # regras + próxima pauta + o que evitar
    python cli.py check   --date D --slot N FILE   # valida um rascunho (JSON ScriptDraft)
    python cli.py add     --date D --slot N FILE   # valida e salva (recusa se tiver erro)
    python cli.py add     ... --force              # salva mesmo com erro, como needs_review
    python cli.py ask-hunter --date D --slot N "question"
    python cli.py replace    --date D --slot N "reason"
    python cli.py status  --date D
"""
from __future__ import annotations
import argparse, json, sys
from datetime import date, datetime, timezone
from pathlib import Path
from pydantic import ValidationError

import config as C
from schema import ScriptDraft, Script, DailyScripts
from memory import Memory
from prompt import RULES, build_topic_message
from validate import assemble, check
from hunter_link import _hunter_api


def handoff(day: str) -> dict:
    p = C.HUNTER_HANDOFF_DIR / f"{day}.json"
    if not p.exists():
        sys.exit(f"Trend Hunter handoff not found: {p}. Run the Trend Hunter first.")
    return json.loads(p.read_text())


def out_path(day: str) -> Path:
    return C.SCRIPTS_DIR / f"{day}.json"


def load_day(day: str) -> dict:
    p = out_path(day)
    if p.exists():
        return json.loads(p.read_text())
    return DailyScripts(date=day, generated_at="", source_handoff=str(C.HUNTER_HANDOFF_DIR / f"{day}.json"),
                        words_per_sec_assumed=C.WORDS_PER_SEC, scripts=[]).model_dump()


def topic_for(day: str, slot: int) -> dict:
    t = next((t for t in handoff(day)["topics"] if t["slot"] == slot), None)
    if not t:
        sys.exit(f"No topic for slot {slot} on {day}.")
    return t


def _series():
    """Series Creator (criador-de-series/series.py), or None. Never fails."""
    try:
        sys.path.insert(0, str(C.BASE_DIR.parent / "criador-de-series"))
        import series as SER
        return SER
    except Exception:  # noqa: BLE001
        return None


def analyst_brief() -> str:
    """Aprendizados do Analista de Desempenho (agente 7). Nunca falha."""
    script = C.BASE_DIR.parent / "analista-de-desempenho" / "analyst.py"
    if not script.exists():
        return ""
    try:
        import subprocess
        p = subprocess.run([sys.executable, str(script), "brief", "--for", "scriptwriter"], cwd=script.parent,
                           capture_output=True, text=True, timeout=120)
        return p.stdout.strip() if p.returncode == 0 else ""
    except Exception:  # noqa: BLE001
        return ""


def cmd_context(a):
    done = load_day(a.date)["scripts"]
    done_slots = {s["slot"] for s in done}
    topics = sorted(handoff(a.date)["topics"], key=lambda t: t["slot"])
    todo = [t for t in topics if t["slot"] not in done_slots]
    if a.slot:
        todo = [topic_for(a.date, a.slot)]
    if not todo:
        print(f"All {len(done)} scripts for {a.date} are done. Nothing to write."); return
    mem = Memory()
    t = todo[0]
    print("# SCRIPTWRITER RULES\n\n" + RULES + "\n\n# YOUR NEXT TOPIC: slot " + str(t["slot"]) + "\n")
    print(build_topic_message(t, a.date, done, mem.recent_patterns(a.date), mem.recent_hooks_and_titles(today=a.date))
          .replace("Write this topic's script and submit it.", ""))
    print(f"\nRemaining slots for {a.date}: {[x['slot'] for x in todo]}")
    print(f"Length: {C.WORDS_MIN}-{C.WORDS_MAX} spoken words (target {C.WORDS_TARGET[0]}-{C.WORDS_TARGET[1]}), "
          f"{C.WORDS_PER_SEC} words/s assumed.")
    SER = _series()
    sb = SER.writer_brief(a.date, t["slot"]) if SER else ""
    if sb:
        print("\n<series_sequel>\n" + sb + "\n</series_sequel>")
    brief = analyst_brief()
    if brief:
        print("\n<performance_learnings>\n" + brief + "\n</performance_learnings>")


def _validate(a):
    raw = Path(a.file).read_text()
    try:
        draft = ScriptDraft.model_validate_json(raw)
    except ValidationError as e:
        print("INVALID FORMAT:\n" + str(e)); sys.exit(2)
    t = topic_for(a.date, a.slot)
    s = assemble(draft, a.slot, t.get("working_title", ""))
    done = [x for x in load_day(a.date)["scripts"] if x["slot"] != a.slot]
    mem = Memory()  # ignora a versão antiga deste mesmo slot (reescrita pedida pela Qualidade)
    mem.items = [m for m in mem.items if not (m["date"] == a.date and m["slot"] == a.slot)]
    SER = _series()
    ser = t.get("series") or {}
    if ser and SER:  # series part: earlier parts' characters may return (Series Creator)
        names = SER.series_names(a.date, a.slot)
        mem.items = [{**m, "characters": [c for c in m.get("characters", [])
                                          if str(c).split(",")[0].strip().lower() not in names]} for m in mem.items]
    errs = check(s, mem, a.date, done)
    errs += _dup_title(s.get("title", ""), a.date, ser.get("id"))
    if ser and not __import__("re").search(rf"\bpart {ser.get('part')}\b", s.get("title", ""), __import__("re").I):
        errs.append(f'This is Part {ser.get("part")} of a series: the title must contain "Part {ser.get("part")}".')
    return s, errs, done


def _dup_title(title: str, day: str, series_id: str | None = None) -> list[str]:
    """Never the same or a very similar title as any other date's topic, script or post (the owner 2026-11-28)."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cacador-de-tendencias"))
        import topic_dedup as T
        for it in T.corpus(exclude_date=day):
            if series_id and it.get("series") == series_id:
                continue  # earlier part of the same series: shared words are expected
            sc = T.title_score(title, it["title"])
            if sc >= T.TITLE_MAX:
                return [f'Title too close ({sc}) to {it["src"]} {it["date"]} slot {it["slot"]}: "{it["title"]}". '
                        "Use a different subject/angle (or `replace` the topic), not a reworded title."]
    except Exception as e:
        print(f"(dedup check skipped: {e})", file=sys.stderr)
    return []


def cmd_check(a):
    s, errs, _ = _validate(a)
    print(f"{s['word_count']} words, ~{s['est_duration_sec']} s, max similarity {s['similarity_max']}")
    if errs:
        print("REJECTED:\n- " + "\n- ".join(errs)); sys.exit(1)
    print("OK: ready to add.")


def cmd_add(a):
    s, errs, done = _validate(a)
    if errs and not a.force:
        print("REJECTED (fix and retry, or use --force after 3 tries):\n- " + "\n- ".join(errs)); sys.exit(1)
    if errs:
        s["status"], s["review_notes"] = "needs_review", errs
    log = Path(C.DATA_DIR / "hunter_dialogue" / f"{a.date}.json")
    s["hunter_dialogue"] = [d for d in (json.loads(log.read_text()) if log.exists() else []) if d["slot"] == a.slot]
    s = Script.model_validate(s).model_dump()
    day = load_day(a.date)
    day["scripts"] = sorted(done + [s], key=lambda x: x["slot"])
    day["generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    day["words_per_sec_assumed"] = C.WORDS_PER_SEC
    DailyScripts.model_validate(day)
    C.SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path(a.date).write_text(json.dumps(day, indent=1, ensure_ascii=False))
    mem = Memory()
    mem.items = [m for m in mem.items if not (m["date"] == a.date and m["slot"] == a.slot)]
    mem.add(a.date, s); mem.save()
    print(f"Saved slot {a.slot} ({s['status']}, {s['word_count']} words) -> {out_path(a.date)}. "
          f"{len(day['scripts'])}/{C.SCRIPTS_PER_DAY} done for {a.date}.")


def _log(day, entry):
    p = C.DATA_DIR / "hunter_dialogue" / f"{day}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    items = json.loads(p.read_text()) if p.exists() else []
    items.append(entry); p.write_text(json.dumps(items, indent=1, ensure_ascii=False))
    return items


def cmd_ask(a):
    n = sum(1 for d in _log_items(a.date) if d["slot"] == a.slot and "question" in d)
    if n >= C.MAX_HUNTER_QUESTIONS:
        sys.exit("Question limit reached for this script. Write with what you have.")
    ans = _hunter_api("answer_question", date=a.date, slot=a.slot, question=a.text)
    if not isinstance(ans, str):
        ans = json.dumps(topic_for(a.date, a.slot), indent=1)
    _log(a.date, {"slot": a.slot, "question": a.text, "answer": ans, "via": "hunter_api"})
    print(ans)


def _log_items(day):
    p = C.DATA_DIR / "hunter_dialogue" / f"{day}.json"
    return json.loads(p.read_text()) if p.exists() else []


def cmd_replace(a):
    n = sum(1 for d in _log_items(a.date) if "replacement_reason" in d)
    if n >= C.MAX_REPLACEMENTS_PER_DAY:
        sys.exit("No replacements left for this date. Find the strongest angle in this topic.")
    exclude = [t["working_title"] for t in handoff(a.date)["topics"]] + [m["topic_title"] for m in Memory().window(today=a.date)]
    new = _hunter_api("replacement_topic", date=a.date, slot=a.slot, reason=a.text, exclude=exclude)
    if not isinstance(new, dict):
        sys.exit("The Trend Hunter could not provide a replacement. Keep the current topic.")
    _log(a.date, {"slot": a.slot, "replacement_reason": a.text, "new_topic": new.get("working_title")})
    print(json.dumps(new, indent=1, ensure_ascii=False))
    print("\nThe handoff now has this topic in that slot. Run `context --slot` again to see it.")


def cmd_status(a):
    d = load_day(a.date)
    for s in d["scripts"]:
        print(f"slot {s['slot']}: {s['status']:12} {s['word_count']} words ~{s['est_duration_sec']} s | {s['title']}")
    print(f"{len(d['scripts'])}/{C.SCRIPTS_PER_DAY} done.")


def cmd_export(a):
    d = load_day(a.date)
    L = [f"# Scripts for {d['date']}\n"]
    for s in d["scripts"]:
        L.append(f"## {s['slot']}. {s['title']}\n\n~{s['est_duration_sec']:.0f} s · {s['word_count']} words · hook: "
                 f"{s['hook_type']} · structure: {s['structure']} · CTA: {s['cta']['type']} · {s['status']}\n")
        L.append("**Characters:** " + "; ".join(f"{c['name']} ({c['look']})" for c in s["characters"]) + "\n")
        L += [f"- **{b['section']}:** {b['voiceover']}\n  - *scene:* {b['visual']}" for b in s["beats"]]
        if s["disclaimer"]: L.append(f"\n*On-screen disclaimer:* {s['disclaimer']}")
        L.append("\n*Fact-check before posting:* " + " | ".join(s["fact_checks"]) + "\n")
    p = C.SCRIPTS_DIR / f"{a.date}.md"; p.write_text("\n".join(L)); print(f"Readable copy -> {p}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    def sub(name, fn, slot=False, file=False, text=False, force=False):
        p = sp.add_parser(name); p.set_defaults(fn=fn)
        p.add_argument("--date", required=True, help="PUBLISH date YYYY-MM-DD (studio works 3 days ahead)")
        p.add_argument("--slot", type=int, required=slot, default=None)
        if file: p.add_argument("file")
        if text: p.add_argument("text")
        if force: p.add_argument("--force", action="store_true")
    sub("context", cmd_context)
    sub("check", cmd_check, slot=True, file=True)
    sub("add", cmd_add, slot=True, file=True, force=True)
    sub("ask-hunter", cmd_ask, slot=True, text=True)
    sub("replace", cmd_replace, slot=True, text=True)
    sub("status", cmd_status)
    sub("export", cmd_export)
    a = ap.parse_args(); a.fn(a)
