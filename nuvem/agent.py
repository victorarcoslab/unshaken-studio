"""Faz com o Gemini (grátis) o que hoje a sessão do Claude faz em cada agente.

Cada agente já tem o mesmo formato: `context` (regras + dados) -> rascunho JSON -> `check` -> `add`.
Aqui o Gemini escreve o rascunho, o checker do próprio agente valida e, se recusar, o Gemini corrige
(até 3 rodadas). O que não passar vira alerta em data/alertas.jsonl para o Claude revisar depois.

    python agent.py trends  --date D
    python agent.py scripts --date D
    python agent.py plans   --date D        # preenche scene/anim dos slot-N.plan.json
    python agent.py seo     --date D
    python agent.py qa      --date D        # veredito visual das folhas de contato
    python agent.py revisor                 # fila do Revisor Geral
"""
from __future__ import annotations
import argparse, json, os, re, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from llm import ask_json, LLMError  # noqa: E402

AG = Path(__file__).resolve().parent.parent          # .../agentes
sys.path.append(str(AG))
import retencao as RET  # noqa: E402  (método de retenção do time, 2026-12-05)
DATA = Path(__file__).parent / "data"
ALERTS = DATA / "alertas.jsonl"
PY = sys.executable
ROUNDS = 4


def sh(args: list[str], cwd: str, timeout: int = 1800) -> tuple[int, str]:
    t0 = time.time()
    r = subprocess.run([PY, *args], cwd=AG / cwd, capture_output=True, text=True, timeout=timeout)
    if time.time() - t0 > 20:
        print(f"   ({' '.join(args[:3])}: {time.time() - t0:.0f}s)", flush=True)
    return r.returncode, (r.stdout + ("\n" + r.stderr if r.stderr.strip() else "")).strip()


def alert(step: str, reason: str, date: str | None = None, slot: int | None = None, severity: str = "review"):
    """Pede ajuda ao Claude: a tarefa de supervisão lê este arquivo uma vez por dia."""
    DATA.mkdir(parents=True, exist_ok=True)
    key = (step, date, slot)
    if ALERTS.exists():
        for line in ALERTS.read_text().splitlines():
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if (o.get("step"), o.get("date"), o.get("slot")) == key and not o.get("resolved"):
                return print(f"ALERTA (já aberto) [{step}] {date or ''} {slot or ''}")
    rec = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "step": step, "date": date,
           "slot": slot, "severity": severity, "reason": reason[:2000], "resolved": False}
    with ALERTS.open("a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"ALERTA [{step}] {date or ''} {('slot ' + str(slot)) if slot else ''}: {reason[:200]}")


def md(rel: str) -> str:
    p = AG / rel
    return p.read_text() if p.exists() else ""


def rejected(out: str) -> bool:
    return bool(re.search(r"\bREJECTED\b|\brejected\b|\bRECUSAD", out))


def draft_loop(name: str, system: str, user: str, check, add, force=None, fallback=None, date=None, slot=None):
    """Gemini escreve -> check -> corrige até ROUNDS vezes -> add. Sem sucesso: force/fallback + alerta."""
    msg, draft_path = user, DATA / "drafts" / f"{name}-{date}-{slot or 0}.json"
    draft_path.parent.mkdir(parents=True, exist_ok=True)
    last = ""
    for rnd in range(ROUNDS):
        try:
            obj = ask_json(system, msg)
        except LLMError as e:
            last = f"LLM falhou: {e}"
            break
        draft_path.write_text(json.dumps(obj, ensure_ascii=False, indent=1))
        code, out = check(draft_path)
        if code == 0 and not rejected(out):
            code, out = add(draft_path)
            if code == 0 and not rejected(out):
                print(f"[{name}] {date} slot {slot}: ok (rodada {rnd + 1})")
                return True
        last = out[-3000:]
        msg = ("IMPORTANT, read first. Your last draft was REJECTED by the checker for these exact reasons:\n"
               + last + "\nChange every field it names to a value NOT listed as already used.\n\n"
               + user + "\n\n<your_previous_draft>\n" + json.dumps(obj, ensure_ascii=False)[:12000]
               + "\n</your_previous_draft>\n\n<checker_output>\n" + last
               + "\n</checker_output>\nThe checker REJECTED it. Fix exactly what it lists (rewrite, do not pad) "
                 "and answer with the full corrected JSON only.")
    if force and draft_path.exists():
        force(draft_path)
    elif fallback:
        fallback()
    alert(name, f"não passou no checker após {ROUNDS} rodadas: {last}", date, slot)
    return False


# ---------------------------------------------------------------- Caçador de Tendências
def trends(date: str):
    if (AG / f"cacador-de-tendencias/data/handoff/{date}.json").exists():
        return print(f"[trends] {date}: handoff já existe")
    _, ctx = sh(["trend_hunter.py", "context", "--date", date], "cacador-de-tendencias")
    system = (md("cacador-de-tendencias/TREND_HUNTER.md") + "\n\nYou are this Trend Hunter. Python already ran "
              "collect/context for you. Answer with ONLY the JSON {\"topics\": [...]} in the exact schema of the briefing.")
    draft_loop("trends", system, ctx,
               check=lambda p: sh(["trend_hunter.py", "save", str(p), "--date", date], "cacador-de-tendencias"),
               add=lambda p: (0, "ok"),
               fallback=lambda: sh(["trend_hunter.py", "select", "--date", date], "cacador-de-tendencias"),
               date=date)


# ---------------------------------------------------------------- Roteirista
def _ready_slots(status_out: str) -> set[int]:
    return {int(m) for m in re.findall(r"slot (\d+): ready", status_out)}


def _used_today(date: str, slot: int) -> str:
    """Diz ao Gemini, de saída, o que os outros slots do dia já usaram (o checker recusa repetição)."""
    f = AG / f"roteirista/data/scripts/{date}.json"
    if not f.exists():
        return ""
    others = [s for s in json.loads(f.read_text()).get("scripts", []) if s.get("slot") != slot]
    used = {k: sorted({str(v) for v in vals if v}) for k, vals in {
        "delivery.tone": [(s.get("delivery") or {}).get("tone") for s in others],
        "hook_type": [s.get("hook_type") for s in others],
        "structure": [s.get("structure") for s in others],
        "story_type": [s.get("story_type") for s in others],
    }.items()}
    return ("\n\n<already_used_today_by_other_slots>\n" + json.dumps(used) +
            "\nYou MUST pick values NOT in these lists for those fields.\n</already_used_today_by_other_slots>")


def _script_system() -> str:
    return (md("roteirista/SCRIPTWRITER.md") + "\n" + RET.WRITER + "\n\nYou are this Scriptwriter. Python runs the commands for you. "
            "Answer with ONLY one JSON object matching ScriptDraft.\n<schema.py>\n" + md("roteirista/schema.py")
            + "\n</schema.py>\n<example>\n" + md("roteirista/fixtures/example_script.json") + "\n</example>")


def write_script(date: str, n: int, why: str = "") -> bool:
    _, ctx = sh(["cli.py", "context", "--date", date, "--slot", str(n)], "roteirista")
    ctx += _used_today(date, n)
    if why:
        ctx += ("\n\n<rewrite_order>\nThe Quality Agent REJECTED the current script of this slot. Write a NEW version "
                "(new hook, new title shape, new body; not a light edit). Reasons:\n" + why + "\n</rewrite_order>")
    A = ["--date", date, "--slot", str(n)]
    return draft_loop("script", _script_system(), ctx,
                      check=lambda p: sh(["cli.py", "check", *A, str(p)], "roteirista"),
                      add=lambda p: sh(["cli.py", "add", *A, str(p)], "roteirista"),
                      force=None if why else (lambda p: sh(["cli.py", "add", *A, str(p), "--force"], "roteirista")),
                      date=date, slot=n)


def scripts(date: str):
    _, st = sh(["cli.py", "status", "--date", date], "roteirista")
    done = {int(m) for m in re.findall(r"slot (\d+): (?:ready|needs_review)", st)}
    for n in range(1, 6):
        if n not in done:
            write_script(date, n)
    sh(["cli.py", "export", "--date", date], "roteirista")


# ---------------------------------------------------------------- Criador de Vídeos (planos de cena)
ENGINE = os.environ.get("VIDEO_ENGINE", "toon")


def plans(date: str, slot: int | None = None, notes: str = ""):
    """Desenha as tomadas de cada slot-N.plan.json. slot+notes = refação pedida pelo QA (redesenha mesmo já feito).
    Motor toon (padrão): o Gemini escreve o desenho e toon_engine valida e grava. Sem Gemini fica o palpite automático."""
    vdir = AG / f"criador-de-videos/data/videos/{date}"
    sys.path.insert(0, str(AG / "criador-de-videos"))
    import toon_engine as TE
    ok = True
    for f in sorted(vdir.glob("slot-*.plan.json")):
        n = int(re.search(r"slot-(\d+)", f.name).group(1))
        plan = json.loads(f.read_text())
        if (slot and n != slot) or (not slot and plan.get("filled_by")):
            continue
        if os.environ.get("VIDEO_ENGINE", "toon") == "traco":
            import traco_engine as TR
            if notes:
                plan.setdefault("qa_notes", []).append(notes[:600])
            good = TR.apply_to_plan(f, lambda system, user_: ask_json(
                system + ("\n\nThe Quality reviewer rejected the previous drawing; fix this:\n" + notes if notes else ""),
                user_, temperature=0.8), log=lambda m: print("[plans] " + m, flush=True))
            plan = json.loads(f.read_text())
            plan["filled_by"] = "gemini" if good else "auto"
            f.write_text(json.dumps(plan, ensure_ascii=False, indent=1))
            if not good:
                ok = False
                alert("plans", f"{f.name}: diretor do Gemini falhou (ficou o desenho automático por palavras-chave)", date, n)
            print(f"[plans] {f.name}: {plan['filled_by']} (traco)", flush=True)
            continue
        user = json.dumps({"title": plan.get("title"), "story_characters": plan.get("characters"),
                           "beats": plan.get("beats"),
                           "shots": [{"index": s["index"], "seconds": s.get("seconds"), "words": s.get("words")}
                                     for s in plan["shots"]]}, ensure_ascii=False)
        home = TE.home_scenes(date, n)
        user += (f"\n\nThis video's own locations are ONLY: {', '.join(home)}. Use all four, in an order that fits the story "
                 "(other videos of the day use the other locations).")
        if notes:
            user += ("\n\nThe Quality reviewer REJECTED the rendered video. Redesign so this is fixed:\n" + notes)
        try:
            ans = ask_json(TE.INSTRUCTIONS, user, temperature=0.9)
            if not isinstance(ans, dict) or len(ans.get("shots") or []) < 0.8 * len(plan["shots"]):
                raise LLMError(f"{len((ans or {}).get('shots') or [])} tomadas, esperado {len(plan['shots'])}")
            TE.apply_to_plan(f, ans)
            by = "gemini"
        except (LLMError, KeyError, TypeError, AttributeError) as e:
            ok = False
            TE.apply_to_plan(f, None)
            by = "auto"
            alert("plans", f"{f.name}: {e} (ficou o desenho automático)", date, n)
        plan = json.loads(f.read_text())
        plan["filled_by"] = by
        f.write_text(json.dumps(plan, ensure_ascii=False, indent=1))
        print(f"[plans] {f.name}: {by}", flush=True)
    return ok


# ---------------------------------------------------------------- Rei do SEO
def write_seo(date: str, n: int, why: str = "") -> bool:
    system = (md("rei-do-seo/SEO_KING.md") + "\n\nYou are this SEO King. Python runs the commands. "
              "Answer with ONLY the JSON draft in the exact schema the context shows.\n<schema.py>\n"
              + md("rei-do-seo/schema.py") + "\n</schema.py>")
    A = ["--date", date, "--slot", str(n)]
    _, ctx = sh(["seo_king.py", "context", *A], "rei-do-seo")
    if why:
        ctx += "\n\n<rewrite_order>\nQuality REJECTED the current SEO package of this slot. Reasons:\n" + why + "\n</rewrite_order>"
    return draft_loop("seo", system, ctx,
                      check=lambda p: sh(["seo_king.py", "check", *A, str(p)], "rei-do-seo"),
                      add=lambda p: sh(["seo_king.py", "add", *A, str(p)], "rei-do-seo"),
                      fallback=lambda: sh(["seo_king.py", "auto", *A], "rei-do-seo"),
                      date=date, slot=n)


def seo(date: str):
    _, st = sh(["seo_king.py", "status", "--date", date], "rei-do-seo")
    m = re.search(r"scripts \[([\d, ]*)\]; SEO done \[([\d, ]*)\]", st)
    have = {int(x) for x in re.findall(r"\d+", m.group(1))} if m else set(range(1, 6))
    done = {int(x) for x in re.findall(r"\d+", m.group(2))} if m else set()
    for n in sorted(have - done):
        write_seo(date, n)
    sh(["seo_king.py", "export", "--date", date], "rei-do-seo")


# ---------------------------------------------------------------- QA e Revisor (visão)
VERDICT_SCHEMA = ('Answer with ONLY {"visual": "pass"|"fail", "seo": "pass"|"fail", "value": "pass"|"fail", '
                  '"bad_shots": [ints], "notes": "concrete reasons", "confidence": 0.0-1.0}')


TOON_NOTE = """

IMPORTANT, the channel's current visual style (approved by the owner on 2026-11-30, engine "toon"): classic stickmen
(round white head, line body, tie) acting with face expressions and arm poses over illustrated backgrounds, cuts
every ~1.3 s alternating close-ups and wide shots, ONE yellow caption word at a time, a yellow hook box in the first
seconds and a green counter box for numbers. Backgrounds and characters are reused on purpose and the only props are
cash, phone and bowl. Do NOT fail a video for: missing detailed props or objects, a background that only loosely fits
the story, a counter shown mid-count (frames catch it while it rises), repeated backgrounds, or simple art.
Fail "visual" ONLY for real defects a viewer would notice: black/blank/garbled frames, characters cut off or missing
when the plan lists them, unreadable or wrong captions, a number on screen that contradicts the narration (after the
count finishes), text overflowing the frame, or expressions clearly opposite to the sentence in most shots."""


TRACO_NOTE = """

IMPORTANT, the channel's current visual style (asked by the owner on 2026-12-01, engine "traco"): STILL illustrations
of stickmen (round white head, black line body, each character with fixed hair/accessories) drawn over simple flat
sets, one still every ~3 seconds with a slow zoom, a short label at the top for numbers, and captions at about 70% of
the height. Nothing is animated on purpose. Do NOT fail a video for: no character motion, simple art, a set that only
loosely fits the story, repeated sets, or missing detailed props.
Fail "visual" ONLY for real defects a viewer would notice: black/blank/garbled frames, characters cut off, a face
covered by a label or caption, unreadable or wrong captions, a label that contradicts the narration, text overflowing
the frame, or expressions clearly opposite to the sentence in most stills."""


def _style_note() -> str:
    return TRACO_NOTE if os.environ.get("VIDEO_ENGINE", "toon") == "traco" else TOON_NOTE


def _images(out: str) -> list[str]:
    return [p for p in re.findall(r"(/\S+\.(?:jpg|jpeg|png))", out) if Path(p).exists()][:8]


def _verdict(kind: str, rules: str, review_out: str):
    v = ask_json(rules + _style_note() + "\n\n" + VERDICT_SCHEMA, review_out + "\n\nThe attached images are the contact sheets "
                 "listed above, in order. LOOK at every frame.", images=_images(review_out), temperature=0.2)
    return v


def _qa_items(date: str) -> list[dict]:
    f = AG / f"qualidade/data/qa/{date}.json"
    return json.loads(f.read_text()).get("items", []) if f.exists() else []


def _do_order(date: str, n: int, order: dict) -> None:
    """Executa uma ordem de refação do QA: comandos direto, passos de SESSÃO com o Gemini."""
    why = "\n".join("- " + r for r in order.get("reasons", []))
    for st in order.get("steps", []):
        if st["kind"].startswith("auto"):
            if st["kind"] == "auto_optional" and not (AG / st["cwd"] / st["cmd"][1]).exists():
                continue
            code, out = sh(st["cmd"][1:], st["cwd"], 3600)
            if code != 0 and st["kind"] == "auto":
                return alert("qa-redo", f"{' '.join(st['cmd'])} falhou: {out[-600:]}", date, n)
        elif st["agent"] == "scriptwriter":
            if not write_script(date, n, why):
                return
        elif st["agent"] == "video_creator":
            plans(date, n, st.get("task", "") + "\n" + why)
        elif st["agent"] == "seo":
            write_seo(date, n, why)


def qa(date: str, passes: int = 3):
    """check -> veredito visual do Gemini -> fix (ordens) -> executa as ordens -> de novo, até passar ou esgotar."""
    rules = md("qualidade/QUALITY.md") + RET.REVIEWER
    done_orders: set[str] = set()
    for _ in range(passes):
        sh(["qa.py", "check", "--date", date], "qualidade", 3600)
        for it in _qa_items(date):
            if it.get("status") != "pending_review":
                continue
            n = it["slot"]
            _, rev = sh(["qa.py", "review", "--date", date, "--slot", str(n)], "qualidade")
            if "pulando" in rev or "Nada para revisar" in rev:
                continue
            _give(date, n, "qa", rules, rev, ["qa.py"], "qualidade")
        _, out = sh(["qa.py", "fix", "--date", date], "qualidade")
        todo = [(it["slot"], it["workorder"]) for it in _qa_items(date)
                if it.get("status") == "needs_review" and it.get("workorder")
                and f"{it['slot']}@{it['workorder'].get('at')}" not in done_orders]
        if not todo:
            break
        for n, order in todo:
            done_orders.add(f"{n}@{order.get('at')}")
            print(f"[qa] slot {n}: refação {order.get('attempt')} — {'; '.join(order.get('reasons', []))[:300]}", flush=True)
            _do_order(date, n, order)
    _, st = sh(["qa.py", "status", "--date", date], "qualidade")
    print(st[-1500:])
    for it in _qa_items(date):
        if it.get("status") != "pass":
            alert("qa", "não aprovado: " + "; ".join(it.get("reasons", []))[:600], date, it["slot"])


def revisor(limit: int = 6):
    rules = md("revisor-geral/REVISOR.md") + RET.REVIEWER
    for _ in range(limit):
        _, nx = sh(["revisor.py", "next"], "revisor-geral")
        m = re.match(r"(\d{4}-\d{2}-\d{2}) (\d+)", nx.strip())
        if not m:
            return
        d, n = m.group(1), int(m.group(2))
        sh(["revisor.py", "check", "--date", d, "--slot", str(n)], "revisor-geral")
        code, rev = sh(["revisor.py", "review", "--date", d, "--slot", str(n)], "revisor-geral")
        if code != 0:
            continue
        _give(d, n, "revisor", rules, rev, ["revisor.py"], "revisor-geral")


def _give(date, n, who, rules, review_out, script, cwd):
    try:
        v = _verdict(who, rules, review_out)
    except LLMError as e:
        sh([*script, "release", "--date", date, "--slot", str(n)], cwd)
        return alert(who, f"sem veredito do Gemini: {e}", date, n)
    keys = {k: ("pass" if v.get(k) == "pass" else "fail") for k in ("visual", "seo", "value")}
    conf = float(v.get("confidence") or 0)
    if conf < 0.6 and all(x == "pass" for x in keys.values()):
        # aprovação insegura: não aprova sozinho, pede o Claude
        sh([*script, "release", "--date", date, "--slot", str(n)], cwd)
        return alert(who, f"Gemini aprovaria com confiança baixa ({conf}): {v.get('notes')}", date, n)
    bad = ",".join(str(int(x)) for x in v.get("bad_shots") or [] if str(x).isdigit())
    notes = "[gemini] " + str(v.get("notes", ""))[:900]
    args = [*script, "verdict", "--date", date, "--slot", str(n), *sum([[f"--{k}", x] for k, x in keys.items()], []),
            "--notes", notes] + (["--bad-shots", bad] if bad else [])
    code, out = sh(args, cwd)
    print(f"[{who}] {date} slot {n}: {keys} conf={conf}")
    if code != 0:
        alert(who, f"verdict falhou: {out[-500:]}", date, n)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["trends", "scripts", "plans", "seo", "qa", "revisor"])
    ap.add_argument("--date")
    a = ap.parse_args()
    fn = globals()[a.step]
    fn() if a.step == "revisor" else fn(a.date)
