#!/usr/bin/env python3
"""Agente de Qualidade (agente 7) — confere cada vídeo do dia antes do Publicador.

  python qa.py check   --date D [--slot N]   checagens automáticas + folhas de contato para a revisão visual
  python qa.py review  --date D [--slot N]   mostra o que a sessão precisa olhar (folhas, falas, cenas, SEO)
  python qa.py verdict --date D --slot N --visual pass|fail --seo pass|fail --value pass|fail [--bad-shots 3,7] --notes "..."
  python qa.py fix     --date D [--run-auto]  ordem de refação para cada vídeo reprovado (máx. QA_MAX_REDOS por dia)
  python qa.py status  --date D               tabela final (é o que o Publicador lê)
  python qa.py next    [--wait MIN]           próximo vídeo pronto e ainda sem revisão: imprime "D N" ou nada
  python qa.py release --date D --slot N      tira uma reserva de revisão travada

Dois revisores em paralelo (QA 1 = pipeline diário, QA 2 = dupla do Criador 2): `--reviewer qa-2` (ou QA_WORKER).
check/review/verdict reservam o vídeo (qa_claims.py); vídeo reservado pelo outro revisor é pulado; verdict libera.

Só sai como "pass" o vídeo que passou em todas as checagens automáticas E na revisão da sessão, para o MESMO
arquivo (sha256). Se o MP4 mudar depois, o aval cai sozinho. Saída: data/qa/<D>.json.
"""
from __future__ import annotations
import argparse
import json
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402
import checks  # noqa: E402
import media  # noqa: E402
import originality  # noqa: E402
import qa_claims as QC  # noqa: E402

AGENT_NAMES = {"scriptwriter": "Roteirista", "narrator": "Narrador", "video_creator": "Criador de Vídeos",
               "seo": "Rei do SEO", "qa": "Qualidade"}
FIX_PRIORITY = ["script", "narration", "replan", "rerender", "visual_variety", "visual", "seo", "blocked_images"]


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def summary_path(day: str) -> Path:
    return C.QA_DIR / f"{day}.json"


def day_dir(day: str) -> Path:
    d = C.QA_DIR / day
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_summary(day: str) -> dict:
    p = summary_path(day)
    if p.exists():
        return json.loads(p.read_text())
    return {"schema_version": "1.0", "agent": "qa", "date": day, "items": []}


def save_summary(day: str, s: dict, slots=None) -> None:
    """Grava data/qa/<day>.json. Com `slots`, mescla só esses itens no arquivo atual (o outro revisor grava o
    mesmo arquivo ao mesmo tempo), sob trava."""
    C.QA_DIR.mkdir(parents=True, exist_ok=True)
    with QC.locked(f"summary-{day}"):
        if slots is not None:
            cur = load_summary(day)
            mine = {it["slot"]: it for it in s["items"] if it["slot"] in set(slots)
                    and not QC.held_by_other(day, it["slot"])}   # nunca sobrescreve vídeo que o outro revisor pegou
            cur["items"] = [it for it in cur["items"] if it["slot"] not in mine] + list(mine.values())
            s = cur
        s["generated_at"] = now()
        s["items"] = sorted(s["items"], key=lambda x: x["slot"])
        tmp = summary_path(day).with_name(f".{day}.{QC.me()}.{__import__('os').getpid()}.tmp")
        tmp.write_text(json.dumps(s, indent=1, ensure_ascii=False))
        tmp.replace(summary_path(day))


def item_of(s: dict, slot: int) -> dict:
    for it in s["items"]:
        if it["slot"] == slot:
            return it
    it = {"slot": slot, "attempts": 0, "history": []}
    s["items"].append(it)
    return it


def slots_of(day: str) -> list[int]:
    found = set()
    for p in (C.SCRIPTS_DIR / f"{day}.json", C.VIDEOS_DIR / day / "manifest.json", C.NARRATION_DIR / day / "manifest.json"):
        d = checks.load_json(p) or {}
        for x in d.get("scripts", d.get("items", [])):
            if x.get("slot") is not None:
                found.add(int(x["slot"]))
    return sorted(found)


# ------------------------------------------------------------------ folhas de contato
def contact_sheets(c: checks.Ctx) -> list[str]:
    from PIL import Image, ImageDraw, ImageFont
    if not c.mp4.exists():
        return []
    shots = c.vjson.get("shot_list") or []
    dur = getattr(c, "duration", 0) or float(c.vitem.get("duration_sec") or 0)
    if shots:
        marks = [(s["index"], (float(s["start"]) + float(s["end"])) / 2, s.get("text", "")) for s in shots]
    else:
        n = 24
        marks = [(i, dur * (i + 0.5) / n, "") for i in range(n)]
    marks.append(("fim", max(0.0, dur - 0.3), "último quadro"))
    tmp = day_dir(c.day) / f"slot-{c.slot}.frames"
    tmp.mkdir(exist_ok=True)
    for old in tmp.glob("*.jpg"):
        old.unlink()
    frames = []
    for idx, t, txt in marks:
        p = media.frame_at(c.mp4, t, tmp / f"{str(idx).zfill(3)}.jpg", 270)
        if p.exists():
            frames.append((idx, t, txt, p))
    try:
        font = ImageFont.truetype(str(C.AGENTES / "criador-de-videos/assets/fonts/Montserrat-ExtraBold.ttf"), 18)
    except Exception:  # noqa: BLE001
        font = ImageFont.load_default()
    per = C.SHEET_COLS * C.SHEET_ROWS
    out = []
    W, H, LAB = 270, 480, 30
    for k in range(0, len(frames), per):
        chunk = frames[k:k + per]
        sheet = Image.new("RGB", (W * C.SHEET_COLS, (H + LAB) * C.SHEET_ROWS), (24, 24, 24))
        dr = ImageDraw.Draw(sheet)
        for j, (idx, t, txt, p) in enumerate(chunk):
            x, y = (j % C.SHEET_COLS) * W, (j // C.SHEET_COLS) * (H + LAB)
            im = Image.open(p).convert("RGB").resize((W, H))
            sheet.paste(im, (x, y + LAB))
            dr.text((x + 6, y + 5), f"tomada {idx} · {t:.1f}s", fill=(255, 230, 120), font=font)
        sp = day_dir(c.day) / f"slot-{c.slot}.sheet-{k // per + 1}.jpg"
        sheet.save(sp, quality=85)
        out.append(str(sp))
    return out


def blank_frames(c: checks.Ctx) -> list[dict]:
    tmp = day_dir(c.day) / f"slot-{c.slot}.frames"
    flat = []
    for p in sorted(tmp.glob("*.jpg")):
        st = media.frame_stats(p)
        if st["std"] < C.BLANK_FRAME_STD:
            flat.append(p.stem)
    return [checks.R("nenhum quadro liso/vazio", not flat, f"quadros lisos nas tomadas {flat}")]


# ------------------------------------------------------------------ status final
def _final_review_fails(it: dict) -> list[dict]:
    """Revisor Geral (revisor-geral/revisor.py): reprovação dele para ESTE MP4 vira falha como as da revisão."""
    fr = it.get("final_review") or {}
    if not fr or fr.get("sha256") != it.get("sha256"):
        return []
    out = []
    for k, agent, fix, label in (("visual", "video_creator", "visual", "Revisor Geral (visual)"),
                                 ("seo", "seo", "seo", "Revisor Geral (SEO)"),
                                 ("value", "scriptwriter", "script", "Revisor Geral (valor/canal)")):
        if fr.get(k) == "fail":
            out.append({"name": label, "ok": False, "severity": "fail", "agent": agent, "fix": fix,
                        "detail": (fr.get("notes") or "") + (f" (tomadas {fr.get('bad_shots')})" if fr.get("bad_shots") else "")})
    return out


def decide(it: dict) -> None:
    fails = [r for r in it.get("checks", []) if not r["ok"] and r["severity"] == "fail"] + _final_review_fails(it)
    v = it.get("verdict")
    v_ok = bool(v) and v.get("sha256") == it.get("sha256") and v.get("visual") == "pass" and v.get("seo") == "pass" \
        and v.get("value") == "pass"
    reasons = [f"{r['name']}: {r['detail']}" for r in fails]
    if v and v.get("sha256") == it.get("sha256"):
        if v.get("visual") == "fail":
            reasons.append(f"revisão visual: {v.get('notes')}" + (f" (tomadas {v.get('bad_shots')})" if v.get("bad_shots") else ""))
        if v.get("seo") == "fail":
            reasons.append(f"revisão do SEO: {v.get('notes')}")
        if v.get("value") == "fail":
            reasons.append(f"valor/originalidade (revisão): {v.get('notes')}")
    v_failed = bool(v) and v.get("sha256") == it.get("sha256") and "fail" in (v.get("visual"), v.get("seo"), v.get("value"))
    if fails or v_failed:
        it["status"] = "needs_review"
    elif not v_ok:
        it["status"] = "pending_review"
        reasons.append("falta a revisão da sessão: visual, SEO e valor/originalidade (qa.py review)"
                       if not (v and v.get("sha256") == it.get("sha256")) else
                       "falta a revisão de valor/originalidade (qa.py verdict ... --value pass|fail)")
    else:
        it["status"] = "pass"
    it["reasons"] = reasons
    by_agent: dict[str, list[str]] = {}
    for r in fails:
        by_agent.setdefault(r["agent"], []).append(f"{r['name']}: {r['detail']}")
    if v and v.get("sha256") == it.get("sha256"):
        if v.get("visual") == "fail":
            by_agent.setdefault("video_creator", []).append(f"revisão visual: {v.get('notes')}")
        if v.get("seo") == "fail":
            by_agent.setdefault("seo", []).append(f"revisão do SEO: {v.get('notes')}")
        if v.get("value") == "fail":
            by_agent.setdefault("scriptwriter", []).append(f"valor/originalidade (revisão): {v.get('notes')}")
    it["reasons_by_agent"] = by_agent
    it["responsible"] = sorted({r["agent"] for r in fails} |
                               ({"video_creator"} if v and v.get("visual") == "fail" and v.get("sha256") == it.get("sha256") else set()) |
                               ({"seo"} if v and v.get("seo") == "fail" and v.get("sha256") == it.get("sha256") else set()) |
                               ({"scriptwriter"} if v and v.get("value") == "fail" and v.get("sha256") == it.get("sha256") else set()))
    fixes = {r["fix"] for r in fails if r.get("fix")}
    if v and v.get("sha256") == it.get("sha256"):
        if v.get("visual") == "fail":
            fixes.add("visual")
        if v.get("seo") == "fail":
            fixes.add("seo")
        if v.get("value") == "fail":
            fixes.add("script")
    it["fixes_needed"] = [f for f in FIX_PRIORITY if f in fixes]
    it["blocked"] = it["fixes_needed"] == ["blocked_images"] or (
        bool(it["fixes_needed"]) and it.get("attempts", 0) >= C.MAX_REDOS)


def cmd_check(day: str, slot: int | None) -> None:
    s = load_summary(day)
    touched = []
    for n in ([slot] if slot else slots_of(day)):
        if not QC.acquire(day, n):
            print(f"slot {n}: em revisão por {QC.held_by_other(day, n) or 'outro revisor'}, pulando")
            continue
        touched.append(n)
        c, res = checks.run_all(day, n)
        it = item_of(s, n)
        sheets = contact_sheets(c) if c.mp4.exists() else []
        if sheets:
            res += blank_frames(c)
        if c.mp4.exists():   # mancha preta do Blender: o vídeo inteiro, 4 quadros/s (revisor-geral/blackscan.py)
            try:
                sys.path.insert(0, str(C.AGENTES / "revisor-geral"))
                import blackscan
                hits = blackscan.scan_cached(c.mp4)
                res.append(checks.R("sem mancha preta (vídeo inteiro)", not hits,
                                    "bloco preto sólido em " + blackscan.describe(hits) + " (re-renderizar)",
                                    "video_creator", "rerender"))
            except Exception as e:  # noqa: BLE001
                res.append(checks.R("sem mancha preta (vídeo inteiro)", False, f"varredura falhou: {e}",
                                    "qa", None, "warn"))
        rec = originality.record_of(c, day_dir(day) / f"slot-{n}.frames" if sheets else None)
        try:
            res += originality.check(c, rec, checks.R)
        except Exception as e:  # noqa: BLE001
            res.append(checks.R("anti-repetição", False, f"erro na checagem: {e}", "qa", None, "warn"))
        if c.script:
            originality.save_record(rec)
        it.update({"title": (c.script or {}).get("title"), "video": str(c.mp4) if c.mp4.exists() else None,
                   "sha256": checks.sha256(c.mp4) if c.mp4.exists() else None,
                   "duration_sec": round(getattr(c, "duration", 0) or 0, 3), "checked_at": now(),
                   "checks": res, "contact_sheets": sheets,
                   "voice_match": {k: v for k, v in (c.voice or {}).items() if k != "windows"} or None})
        decide(it)
        bad = [r for r in res if not r["ok"]]
        print(f"slot {n}: {it['status']}  ({len(res) - len(bad)}/{len(res)} ok)  {it.get('title')}")
        for r in bad:
            tag = "REPROVA" if r["severity"] == "fail" else "aviso  "
            print(f"   {tag} [{AGENT_NAMES.get(r['agent'], r['agent'])}] {r['name']}: {r['detail']}")
        if it["status"] != "pending_review":
            QC.release(day, n)            # nada para a sessão olhar (reprovado no automático): solta
    save_summary(day, s, touched)
    print(f"\n-> {summary_path(day)}")


def cmd_review(day: str, slot: int | None) -> None:
    s = load_summary(day)
    todo = [it for it in s["items"] if (slot is None or it["slot"] == slot) and it.get("contact_sheets")]
    for it in list(todo):
        if not QC.acquire(day, it["slot"]):
            print(f"slot {it['slot']}: em revisão por {QC.held_by_other(day, it['slot']) or 'outro revisor'}, pulando")
            todo.remove(it)
    if not todo:
        print("Nada para revisar (rode qa.py check antes; vídeos sem MP4 não têm folha de contato).")
    for it in todo:
        c = checks.Ctx(day, it["slot"])
        print("=" * 100)
        print(f"SLOT {it['slot']} — {it.get('title')}   status agora: {it['status']}")
        print("Folhas de contato (abra cada uma com a ferramenta Read e OLHE):")
        for p in it["contact_sheets"]:
            print("   ", p)
        print("\nTomadas (o que deveria aparecer):")
        for sh in c.vjson.get("shot_list", []):
            print(f"   {sh['index']:>2} {sh['start']:6.1f}s  fala: {sh.get('text', '')!r}\n"
                  f"      cena pedida: {sh.get('scene', '')}")
        sd = c.seo or {}
        print("\nSEO:")
        print("   YouTube:", sd.get("youtube", {}).get("title"))
        print("  ", (sd.get("youtube", {}).get("description") or "").replace("\n", " / "))
        print("   TikTok :", (sd.get("tiktok", {}).get("caption") or "").replace("\n", " / "),
              "| capa:", sd.get("tiktok", {}).get("cover_text"))
        hist = originality.earlier(originality.load_history(), {"date": day, "slot": it["slot"]}, 14)
        if hist:
            print("\nVídeos recentes do canal (o de hoje tem de ser claramente diferente destes):")
            for h in hist[-15:]:
                print(f"   {h['date']} s{h['slot']} [{h.get('hook_type')}/{h.get('structure')}] {h['title']} | gancho: {h['hook'][:80]}")
        print("\nFala completa (narração de hoje):")
        print("  ", c.narr_text or c.script_text)
        fails = [r for r in it.get("checks", []) if not r["ok"]]
        if fails:
            print("\nO automático já achou:")
            for r in fails:
                print(f"   - {r['name']}: {r['detail']}")
        print(f"\nDepois: python qa.py verdict --date {day} --slot {it['slot']} --visual pass|fail --seo pass|fail "
              f"--value pass|fail [--bad-shots 3,7] --notes \"...\"\n")


def cmd_verdict(a) -> None:
    if not QC.acquire(a.date, a.slot):
        sys.exit(f"slot {a.slot}: em revisão por {QC.held_by_other(a.date, a.slot)}; não dê veredito nele.")
    s = load_summary(a.date)
    it = item_of(s, a.slot)
    if not it.get("sha256"):
        sys.exit("Rode qa.py check antes (sem vídeo checado para este slot).")
    cur = checks.sha256(Path(it["video"]))
    if cur != it["sha256"]:
        sys.exit("O MP4 mudou depois da checagem: rode qa.py check --slot N de novo.")
    if "fail" in (a.visual, a.seo, a.value) and not (a.notes or "").strip():
        sys.exit("Reprovação precisa de --notes dizendo o que está errado (vai para o agente que refaz).")
    bad = [int(x) for x in (a.bad_shots or "").replace(" ", "").split(",") if x.strip().isdigit()]
    it["verdict"] = {"visual": a.visual, "seo": a.seo, "value": a.value, "notes": a.notes or "", "bad_shots": bad,
                     "sha256": cur, "at": now(), "by": "claude_session", "reviewer": QC.me()}
    it["reviewed_by"] = QC.me()
    decide(it)
    save_summary(a.date, s, [a.slot])
    QC.release(a.date, a.slot)
    print(f"slot {a.slot}: {it['status']}" + (f" — {'; '.join(it['reasons'])}" if it["reasons"] else ""))


# ------------------------------------------------------------------ ordens de refação
def workorder(day: str, n: int, it: dict) -> list[dict]:
    """Passos em ordem. kind=auto: comando que o QA pode rodar sozinho. kind=session: a sessão faz (LLM)."""
    VC = "criador-de-videos"
    plan = f"{VC}/data/videos/{day}/slot-{n}.plan.json"
    render = {"kind": "auto", "agent": "video_creator", "cwd": VC,
              "cmd": ["python", "video_creator.py", "--date", day, "--slot", str(n)]}
    covers = {"kind": "auto_optional", "agent": "seo", "cwd": VC, "cmd": ["python", "covers.py", "--date", day]}
    replan = [
        {"kind": "auto", "agent": "video_creator", "cwd": VC,
         "cmd": ["python", "video_creator.py", "--date", day, "--slot", str(n), "--plan-only"]},
        {"kind": "session", "agent": "video_creator",
         "task": f"Preencha `scene` e `anim` de TODAS as tomadas de {plan} seguindo o campo `instructions` do arquivo "
                 "(personagens que AGEM a fala, todo número falado vira gráfico animado, gancho forte na 1a tomada, "
                 "4+ cenários; veja criador-de-videos/GUIA_DE_ESTILO.md seção 0)."},
        render]
    why = it.get("reasons_by_agent", {})
    seo_why = "; ".join(why.get("seo", [])) or "o vídeo foi refeito, o pacote precisa bater com o novo render"
    seo = [{"kind": "session", "agent": "seo",
            "task": f"Refaça o SEO do slot {n} seguindo rei-do-seo/SEO_KING.md (context, rascunho, check, "
                    f"`add --slot {n} --force`, export). Motivos: " + seo_why
                    + f". Se não der, `python seo_king.py auto --date {day} --slot {n}` (fica needs_review)."}, covers]
    narr = [{"kind": "auto", "agent": "narrator", "cwd": "narrador",
             "cmd": ["python", "narrator.py", "run", "--date", day, "--slots", str(n)]}]
    script = [{"kind": "session", "agent": "scriptwriter",
               "task": f"Reescreva o roteiro do slot {n} seguindo roteirista/SCRIPTWRITER.md (60-90 s falados, "
                       f"nunca menos de 60 s), com ângulo, gancho e estrutura diferentes dos vídeos recentes e uma lição concreta "
                       f"e útil. Motivos: " + "; ".join(why.get("scriptwriter", []))}]
    v = it.get("verdict") or {}
    fr = it.get("final_review") or {}
    if fr.get("visual") == "fail" and fr.get("sha256") == it.get("sha256") and v.get("visual") != "fail":
        v = fr
    visual = [{"kind": "session", "agent": "video_creator",
               "task": f"Em {plan}, reescreva o `scene` das tomadas {v.get('bad_shots') or '(as citadas)'} para "
                       f"corrigir: {v.get('notes')} (e o `anim` delas, que é o que é desenhado). Não mude `index` nem o número de tomadas."}, render]
    f = it.get("fixes_needed", [])
    steps: list[dict] = []
    cx = checks.Ctx(day, n)
    if "replan" in f and "script" not in f and "narration" not in f and checks.plan_ready(cx):
        # o plano de hoje já está pronto (ex.: o vídeo só ficou velho): basta renderizar de novo
        f = ["rerender"] + [x for x in f if x != "replan"]
    if "script" in f:
        steps = script + narr + replan + seo
    elif "narration" in f:
        steps = narr + replan + seo
    elif "replan" in f:
        steps = replan
    elif "rerender" in f:
        steps = [render]
    if "visual_variety" in f and not steps:
        dup = next((r["detail"] for r in it.get("checks", []) if r["name"].startswith("imagens não recicladas")), "")
        steps = [{"kind": "session", "agent": "video_creator",
                  "task": f"Em {plan}, reescreva o `scene` das tomadas citadas para imagens NOVAS (outro lugar, outro "
                          f"enquadramento, outra paleta/hora do dia, outros objetos), sem perder o sentido da fala e os "
                          f"personagens fixos: o YouTube corta a monetização de vídeo que recicla as mesmas cenas. {dup}"},
                 render]
    if "visual" in f and not steps:
        steps = visual
    # se o vídeo vai ser refeito por outro motivo, a revisão visual vale para o render novo (revisar de novo depois)
    if "seo" in f and not any(s["agent"] == "seo" for s in steps):
        steps += seo
    if steps and steps[-1] is not covers and any(s.get("cmd") == render["cmd"] for s in steps) \
            and not any(s["agent"] == "seo" for s in steps):
        # um render novo muda o arquivo: o SEO precisa apontar para ele de novo (duração / arquivo)
        steps.append({"kind": "auto_optional", "agent": "seo", "cwd": "rei-do-seo",
                      "cmd": ["python", "seo_king.py", "export", "--date", day]})
    return steps


def feedback(day: str, n: int, it: dict) -> None:
    C.FEEDBACK_DIR.mkdir(parents=True, exist_ok=True)
    for ag in it.get("responsible", []):
        rec = {"date": day, "slot": n, "at": now(), "attempt": it.get("attempts", 0),
               "reasons": it.get("reasons_by_agent", {}).get(ag) or list(it.get("reasons", [])),
               "fixes": it.get("fixes_needed"), "title": it.get("title")}
        with open(C.FEEDBACK_DIR / f"{ag}.jsonl", "a") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def cmd_fix(day: str, run_auto: bool) -> None:
    s = load_summary(day)
    any_order = False
    touched = []
    for it in s["items"]:
        n = it["slot"]
        if not QC.acquire(day, n):
            print(f"slot {n}: em revisão por {QC.held_by_other(day, n) or 'outro revisor'}, pulando")
            continue
        touched.append(n)
        decide(it)
        if it["status"] not in ("needs_review",) or not it.get("fixes_needed"):
            continue
        if it["fixes_needed"] == ["blocked_images"]:
            print(f"slot {n}: bloqueado — arte provisória; só sai quando o Criador de Vídeos tiver as cenas finais.")
            continue
        if it.get("attempts", 0) >= C.MAX_REDOS:
            print(f"slot {n}: já refeito {it['attempts']}x hoje; fica needs_review (não posta). Motivos: "
                  + "; ".join(it["reasons"]))
            continue
        steps = workorder(day, n, it)
        if not steps:
            continue
        any_order = True
        it["attempts"] = it.get("attempts", 0) + 1
        order = {"at": now(), "attempt": it["attempts"], "reasons": it["reasons"], "steps": steps}
        it["history"] = (it.get("history") or []) + [order]
        it["workorder"] = order
        feedback(day, n, it)
        print(f"\nslot {n}: ORDEM DE REFAÇÃO {it['attempts']}/{C.MAX_REDOS} para "
              + ", ".join(AGENT_NAMES.get(a, a) for a in it["responsible"]))
        for r in it["reasons"]:
            print("   motivo:", r)
        for i, st in enumerate(steps, 1):
            who = AGENT_NAMES.get(st["agent"], st["agent"])
            if st["kind"].startswith("auto"):
                print(f"   {i}. [{who}] (cd {st['cwd']} && {' '.join(st['cmd'])})"
                      + ("  (se existir)" if st["kind"] == "auto_optional" else ""))
            else:
                print(f"   {i}. [{who}] SESSÃO: {st['task']}")
        if run_auto and all(st["kind"].startswith("auto") for st in steps):
            for st in steps:
                cwd = C.AGENTES / st["cwd"]
                if st["kind"] == "auto_optional" and not (cwd / st["cmd"][1]).exists():
                    continue
                print(f"   -> rodando: {' '.join(st['cmd'])}")
                r = subprocess.run(st["cmd"], cwd=cwd)
                if r.returncode != 0 and st["kind"] == "auto":
                    print(f"   !! falhou (código {r.returncode}); parando este slot")
                    break
            print(f"   -> agora: python qa.py check --date {day} --slot {n}")
        elif run_auto:
            print("   (tem passo de SESSÃO: a sessão executa os passos na ordem, depois qa.py check)")
    save_summary(day, s, touched)
    for n in touched:
        QC.release(day, n)
    if not any_order:
        print("Nenhuma refação a pedir.")


def cmd_status(day: str) -> None:
    s = load_summary(day)
    if not s["items"]:
        print(f"Sem checagem para {day}.")
        return
    for it in s["items"]:
        print(f"slot {it['slot']}: {it.get('status'):<15} tentativas {it.get('attempts', 0)}/{C.MAX_REDOS}  {it.get('title')}")
        for r in it.get("reasons", []):
            print("     -", r)
    ok = sum(1 for it in s["items"] if it.get("status") == "pass")
    print(f"\n{ok}/{len(s['items'])} aprovados para o Publicador.")


# ------------------------------------------------------------------ fila dos dois revisores
RENDER_CLAIMS = C.AGENTES / "criador-de-videos" / "data" / "claims"


def _rendering(day: str, slot: int, worker: str | None = None) -> bool:
    """Há um render vivo (reserva do Criador com sinal há < 20 min) para este slot / deste criador."""
    import time
    for f in ([RENDER_CLAIMS / day / f"slot-{slot}.json"] if slot else RENDER_CLAIMS.glob("20*/slot-*.json")):
        try:
            if time.time() - f.stat().st_mtime > 20 * 60:
                continue
            w = (json.loads(f.read_text()) or {}).get("worker")
        except Exception:  # noqa: BLE001
            continue
        if worker is None or w == worker:
            return True
    return False


def queue(prefer: str | None = None) -> list[tuple[str, int, str]]:
    """Vídeos prontos que ainda precisam de revisão: (data, slot, quem renderizou), os de `prefer` primeiro,
    na ordem do buffer (hoje+1 .. +7, hoje). Pula: sem SEO no dia, render em andamento, já revisado para
    este MP4 (pass ou reprovado — reprovado vai para o `fix` do pipeline), reservado pelo outro revisor."""
    from datetime import timedelta
    t = datetime.now(timezone.utc).date()
    out = []
    for i in (*range(1, 8), 0):
        day = (t + timedelta(days=i)).isoformat()
        man = checks.load_json(C.VIDEOS_DIR / day / "manifest.json") or {}
        if not (C.SEO_DIR / f"{day}.json").exists():
            continue
        summ = {it["slot"]: it for it in load_summary(day)["items"]}
        for v in man.get("items", []):
            n = v.get("slot")
            mp4 = C.VIDEOS_DIR / day / f"slot-{n}.mp4"
            if n is None or v.get("status") not in ("ready", "needs_review") or not mp4.exists():
                continue
            if _rendering(day, n) or QC.held_by_other(day, n):
                continue
            q = summ.get(n) or {}
            if q.get("sha256") == checks.sha256(mp4) and q.get("status") in ("pass", "needs_review"):
                continue
            out.append((day, n, v.get("rendered_by") or "?"))
    if prefer:
        out.sort(key=lambda r: r[2] != prefer)
    return out


def cmd_next(a) -> None:
    import time
    prefer = a.prefer if a.prefer != "any" else None
    t0 = time.time()
    while True:
        q = queue(prefer)
        if q:
            print(f"{q[0][0]} {q[0][1]}")
            return
        if not a.wait or time.time() - t0 > a.wait * 60 or not _rendering("", 0, a.follow):
            return
        time.sleep(30)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reviewer", help="nome deste revisor (qa-1, qa-2); padrão: $QA_WORKER ou qa-1")
    sub = ap.add_subparsers(dest="cmd", required=True)
    today = date.today().isoformat()
    p = sub.add_parser("next")
    p.add_argument("--prefer", default="criador-2", help="revisa primeiro os vídeos deste criador ('any' = sem preferência)")
    p.add_argument("--wait", type=float, default=0,
                   help="se não houver nada, espera até MIN minutos enquanto --follow ainda renderiza")
    p.add_argument("--follow", default="criador-2")
    p = sub.add_parser("release")
    p.add_argument("--date", required=True)
    p.add_argument("--slot", type=int, required=True)
    for name in ("check", "review", "fix", "status", "verdict"):
        p = sub.add_parser(name)
        p.add_argument("--date", default=today)
        p.add_argument("--slot", type=int, required=name == "verdict")
        if name == "fix":
            p.add_argument("--run-auto", action="store_true")
        if name == "verdict":
            p.add_argument("--visual", choices=["pass", "fail"], required=True)
            p.add_argument("--seo", choices=["pass", "fail"], required=True)
            p.add_argument("--value", choices=["pass", "fail"], required=True,
                           help="ensina algo útil e não é cópia/variação de vídeo recente")
            p.add_argument("--bad-shots", default="")
            p.add_argument("--notes", default="")
    a = ap.parse_args()
    if a.reviewer:
        import os
        os.environ["QA_WORKER"] = a.reviewer
    if a.cmd == "next":
        return cmd_next(a)
    if a.cmd == "release":
        QC.release(a.date, a.slot, force=True)
        return print(f"reserva de revisão {a.date} slot {a.slot} liberada")
    if a.cmd == "check":
        cmd_check(a.date, a.slot)
    elif a.cmd == "review":
        cmd_review(a.date, a.slot)
    elif a.cmd == "verdict":
        cmd_verdict(a)
    elif a.cmd == "fix":
        cmd_fix(a.date, a.run_auto)
    else:
        cmd_status(a.date)


if __name__ == "__main__":
    main()
