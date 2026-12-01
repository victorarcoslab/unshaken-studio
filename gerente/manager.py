#!/usr/bin/env python3
"""Gerente do escritório (agente #9).

Confere se cada etapa do pipeline diário terminou, diz o que refazer, guarda as
tentativas (máx. 2 por etapa por dia) e escreve o relatório diário em português.

Uso:
    python manager.py check  [--date D] [--json]   # situação de cada etapa + ações
    python manager.py retry  STEP [--date D]       # registra uma tentativa (retorna erro se passou do limite)
    python manager.py escalate STEP "motivo" [--date D]   # marca falha que só o the owner resolve
    python manager.py report [--date D]            # escreve relatorios/<D>.md e imprime
    python manager.py mark-delivered [--date D]    # relatório já entregue no chat
    python manager.py office STATE "tarefa"        # status do Gerente no escritório isométrico

Só lê os arquivos dos outros agentes; nunca edita os dados deles.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STATE_DIR = HERE / "data" / "state"
REPORT_DIR = HERE / "relatorios"
MAX_RETRIES = 2
ACTIVE_MIN = 20          # arquivo mexido há menos que isso = etapa ainda rodando
SLOTS = [1, 2, 3, 4, 5]
BRT = ZoneInfo("America/Sao_Paulo")
NY = ZoneInfo("America/New_York")


# ---------------------------------------------------------------- utilidades
def load(path: Path, default=None):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def today() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")


def parse_ts(s):
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)
    except Exception:
        return None


def brt(s) -> str:
    t = parse_ts(s)
    return t.astimezone(BRT).strftime("%d/%m %H:%M") if t else "?"


def state_path(d):
    return STATE_DIR / f"{d}.json"


def load_state(d):
    return load(state_path(d), {"date": d, "retries": {}, "escalations": {}, "log": [], "report_delivered": False})


def save_state(d, st):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    state_path(d).write_text(json.dumps(st, ensure_ascii=False, indent=1))


def newest_mtime(paths):
    m = 0.0
    for p in paths:
        try:
            if p.is_dir():
                for q in p.iterdir():
                    m = max(m, q.stat().st_mtime)
            elif p.exists():
                m = max(m, p.stat().st_mtime)
        except Exception:
            pass
    return m


def by_slot(items):
    out = {}
    for it in items or []:
        try:
            out[int(it.get("slot"))] = it
        except Exception:
            pass
    return out


# ---------------------------------------------------------------- etapas
def step(name, label, ok, detail, fix=None, needs_session=False, blocking=True, slots_missing=None):
    return {"step": name, "label": label, "ok": bool(ok), "detail": detail, "fix": fix,
            "needs_session": needs_session, "blocking": blocking, "slots_missing": slots_missing or []}


def check(d: str) -> dict:
    A = ROOT
    steps = []

    # 0.5 Analista
    rep = A / "analista-de-desempenho/data/reports" / f"{d}.md"
    steps.append(step("analyst", "Analista de desempenho", rep.exists(),
                      "relatório do dia escrito" if rep.exists() else "não rodou hoje",
                      fix="PIPELINE 0.5: cd analista-de-desempenho && python analyst.py run (+ ANALYST.md)",
                      needs_session=True, blocking=False))

    # 1 Caçador
    h = load(A / "cacador-de-tendencias/data/handoff" / f"{d}.json", {}) or {}
    n = len(h.get("topics", []))
    steps.append(step("trends", "Caçador de tendências", n >= 5, f"{n}/5 temas",
                      fix="PIPELINE 1 (TREND_HUNTER.md); se falhar 3x: python trend_hunter.py select",
                      needs_session=True))

    # 2 Roteirista
    sc = by_slot((load(A / "roteirista/data/scripts" / f"{d}.json", {}) or {}).get("scripts"))
    miss = [s for s in SLOTS if sc.get(s, {}).get("status") != "ready"]
    steps.append(step("scripts", "Roteirista", not miss, f"{5-len(miss)}/5 roteiros prontos",
                      fix="PIPELINE 2 (roteirista/SCRIPTWRITER.md, retoma de cli.py status)",
                      needs_session=True, slots_missing=miss))

    # 3 Narrador
    nm = by_slot((load(A / "narrador/data/audio" / d / "manifest.json", {}) or {}).get("items"))
    miss = [s for s in SLOTS if nm.get(s, {}).get("status") != "ready"]
    steps.append(step("narration", "Narrador", not miss, f"{5-len(miss)}/5 narrações",
                      fix="cd narrador && python narrator.py run --date D (só os slots que faltam: --slots ...)",
                      slots_missing=miss))

    # 4 Criador de vídeos: planos com cenas + vídeos
    vdir = A / "criador-de-videos/data/videos" / d
    plan_miss = []
    for s in SLOTS:
        p = load(vdir / f"slot-{s}.plan.json")
        if not p or any(not (sh.get("spec") or sh.get("reuse_image_of") is not None) for sh in p.get("shots", [])):
            plan_miss.append(s)
    steps.append(step("plans", "Criador: planos de cena", not plan_miss, f"{5-len(plan_miss)}/5 planos com cenas",
                      fix="PIPELINE 4.1-4.2: video_creator.py --plan-only e escrever scene/spec de cada tomada",
                      needs_session=True, slots_missing=plan_miss))
    vm = by_slot((load(vdir / "manifest.json", {}) or {}).get("items"))
    miss = [s for s in SLOTS if not (vm.get(s, {}).get("status") == "ready" and (vdir / f"slot-{s}.mp4").exists())]
    steps.append(step("videos", "Criador de vídeos", not miss, f"{5-len(miss)}/5 vídeos renderizados",
                      fix="cd criador-de-videos && python video_creator.py --date D --slot N (~25 min cada)",
                      slots_missing=miss))

    # 5 SEO
    seo = by_slot((load(A / "rei-do-seo/data/seo" / f"{d}.json", {}) or {}).get("items"))
    miss = [s for s in SLOTS if seo.get(s, {}).get("status") not in ("ready",)]
    steps.append(step("seo", "Rei do SEO", not miss, f"{5-len(miss)}/5 SEO prontos",
                      fix="PIPELINE 5 (SEO_KING.md); se não der: python seo_king.py auto --date D",
                      needs_session=True, slots_missing=miss))
    cov_miss = [s for s in SLOTS if s in vm and not (vdir / f"slot-{s}.cover.jpg").exists()]
    steps.append(step("covers", "Capas", not cov_miss, "capas ok" if not cov_miss else f"faltam capas {cov_miss}",
                      fix="cd criador-de-videos && python covers.py --date D", blocking=False, slots_missing=cov_miss))

    # 5.5 Qualidade
    qa = by_slot((load(A / "qualidade/data/qa" / f"{d}.json", {}) or {}).get("items"))
    passed = [s for s in SLOTS if qa.get(s, {}).get("status") == "pass"]
    rendered = [s for s in SLOTS if s not in miss_of(steps, "videos")]
    unchecked = [s for s in rendered if s not in qa or (qa[s].get("sha256") and vm.get(s) and
                 qa[s].get("checked_at") and _mtime(vdir / f"slot-{s}.mp4") > (parse_ts(qa[s]["checked_at"]) or dt.datetime.min.replace(tzinfo=dt.timezone.utc)).timestamp())]
    rejected = [s for s in rendered if s in qa and qa[s].get("status") != "pass" and s not in unchecked]
    steps.append(step("qa", "Qualidade", len(passed) == 5, f"{len(passed)}/5 aprovados"
                      + (f"; sem conferir {unchecked}" if unchecked else "") + (f"; reprovados {rejected}" if rejected else ""),
                      fix="PIPELINE 5.5 (qualidade/QUALITY.md) nos slots renderizados",
                      needs_session=True, slots_missing=[s for s in SLOTS if s not in passed]))

    # 6 Publicador
    posts = [p for p in (load(A / "publicador/data/posts.json", []) or []) if p.get("date") == d]
    yt = sorted({p["slot"] for p in posts if p.get("platform") == "youtube" and p.get("state") in ("scheduled", "published")})
    pend = [s for s in passed if s not in yt]
    steps.append(step("publisher", "Publicador", not pend, f"YouTube agendados {yt or 'nenhum'}"
                      + (f"; aprovados sem post {pend}" if pend else ""),
                      fix="cd publicador && python publisher.py run --date D", slots_missing=pend))
    kit = load(A / "publicador/tiktok-manual" / d / "kit.json", {}) or {}
    kit_miss = [s for s in passed if str(s) not in kit]
    steps.append(step("tiktok_kit", "Kit TikTok", not kit_miss, f"{len(kit)} vídeos no kit",
                      fix="cd publicador && python publisher.py run --date D", blocking=False, slots_missing=kit_miss))

    # atividade recente = alguém ainda trabalhando
    watch = [vdir, A / "criador-de-videos/data/cache/blender", A / "narrador/data/audio" / d,
             A / "roteirista/data/scripts", A / "rei-do-seo/data/seo", A / "qualidade/data/qa",
             A / "qualidade/data/qa" / d, A / "publicador/data"]
    last = newest_mtime(watch)
    idle_min = (time.time() - last) / 60 if last else 9999

    st = load_state(d)
    for s in steps:
        s["retries"] = st["retries"].get(s["step"], 0)
        s["escalated"] = st["escalations"].get(s["step"])
    done = all(s["ok"] for s in steps if s["blocking"])
    first_bad = next((s for s in steps if not s["ok"] and s["blocking"]), None)
    return {"date": d, "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "complete": done, "active": idle_min < ACTIVE_MIN, "idle_minutes": round(idle_min, 1),
            "next_step": first_bad["step"] if first_bad else None, "steps": steps}


def _mtime(p: Path) -> float:
    try:
        return p.stat().st_mtime
    except Exception:
        return 0.0


def miss_of(steps, name):
    for s in steps:
        if s["step"] == name:
            return s["slots_missing"]
    return []


def buffer_rows():
    """Reserva de 7 dias (agentes/buffer.py, do Caçador): uma linha por data, hoje..hoje+7."""
    import subprocess
    try:
        out = subprocess.run([sys.executable, str(ROOT / "buffer.py"), "--json"], capture_output=True,
                             text=True, timeout=120, cwd=str(ROOT)).stdout
        return json.loads(out)
    except Exception:
        return []


# ---------------------------------------------------------------- relatório
def yt_link(pid):
    return f"https://youtube.com/shorts/{pid}"


def report(d: str) -> str:
    A = ROOT
    c = check(d)
    st = load_state(d)
    allposts = load(A / "publicador/data/posts.json", []) or []
    seo = by_slot((load(A / "rei-do-seo/data/seo" / f"{d}.json", {}) or {}).get("items"))
    qa = by_slot((load(A / "qualidade/data/qa" / f"{d}.json", {}) or {}).get("items"))
    L = [f"# Relatório do dia {dt.date.fromisoformat(d).strftime('%d/%m')} · Unshaken Tales (canal estoico)", ""]

    # status geral
    passed = [s for s in SLOTS if qa.get(s, {}).get("status") == "pass"]
    L.append(("✅ Dia completo: 5/5 vídeos aprovados." if len(passed) == 5 else
              f"🟡 {len(passed)}/5 vídeos aprovados hoje.") + (" Ainda em andamento." if c["active"] and not c["complete"] else ""))
    L.append("")

    # reserva de 3 dias
    rows = [r for r in buffer_rows() if r.get("date", "") > d]
    if rows:
        L.append("**Reserva dos próximos 7 dias**")
        for r in rows:
            day = dt.date.fromisoformat(r["date"]).strftime("%d/%m")
            L.append(f"- {day}: " + ("✅ 5/5 prontos e agendados" if r.get("complete") else
                     f"{r.get('qa_pass',0)}/5 aprovados, {r.get('youtube_scheduled',0)}/5 agendados no YouTube"))
        if rows and not rows[0].get("complete"):
            L.append(f"- ⚠️ Amanhã ainda está incompleto; a equipe está produzindo o que falta.")
        L.append("")

    # postados hoje
    L.append("**Postado / agendado**")
    today_posts = [p for p in allposts if p.get("date") == d and p.get("state") in ("scheduled", "published")]
    if not today_posts:
        L.append("- Nada postado hoje.")
    for p in sorted(today_posts, key=lambda p: (p["slot"], p["platform"] != "youtube")):
        when = brt(p.get("publish_at_utc"))
        if p["platform"] == "youtube":
            L.append(f"- YouTube, vídeo {p['slot']}: [{p.get('title','')}]({yt_link(p.get('platform_id',''))}) às {when}")
        else:
            L.append(f"- TikTok, vídeo {p['slot']}: {p.get('title','')} ({'postado' if p.get('state')=='published' else ('horário passou, aguardando confirmação:' if (parse_ts(p.get('publish_at_utc')) or dt.datetime.max.replace(tzinfo=dt.timezone.utc)) < dt.datetime.now(dt.timezone.utc) else 'agendado')} {when}{' via Zernio' if p.get('via')=='zernio' else ''})")
    L.append("")

    # métricas de ontem
    y = (dt.date.fromisoformat(d) - dt.timedelta(days=1)).isoformat()
    yp = [p for p in allposts if p.get("date") == y and p.get("state") in ("scheduled", "published")]
    L.append("**Ontem**")
    if not yp:
        L.append("- Nenhum vídeo de ontem para medir.")
    else:
        tot = 0
        for p in sorted(yp, key=lambda p: (p["slot"], p["platform"])):
            snaps = [s for s in p.get("snapshots", []) if s.get("views") is not None]
            if snaps:
                s = snaps[-1]
                tot += s["views"] or 0
                L.append(f"- {'YouTube' if p['platform']=='youtube' else 'TikTok'} vídeo {p['slot']}: {s['views']} views, {s.get('likes',0)} likes, {s.get('comments',0)} comentários ({s.get('age_h','?')} h)")
            else:
                L.append(f"- {'YouTube' if p['platform']=='youtube' else 'TikTok'} vídeo {p['slot']}: sem métrica ainda" + (" (postado à mão, sem métrica automática)" if p.get("manual") else ""))
        L.append(f"- Total medido: {tot} views")
    L.append("")

    # o que funcionou (analista)
    lr = load(A / "analista-de-desempenho/data/learnings.json", {}) or {}
    L.append("**O que funcionou**")
    lines = []
    for agent, info in (lr.get("agents") or {}).items():
        for k in ("findings", "leaning"):
            for x in (info.get(k) or [])[:2]:
                lines.append(f"- {x if isinstance(x, str) else x.get('text') or json.dumps(x, ensure_ascii=False)}")
    if lr.get("status") == "no_data" or not lines:
        L.append("- Ainda sem dados suficientes (o Analista começa a medir 24 h depois dos primeiros posts).")
    else:
        L += lines[:3]
    L.append("")

    # falhas
    L.append("**Falhas e correções**")
    bad = [s for s in c["steps"] if not s["ok"]]
    buf_bad = [r for r in rows if not r.get("complete")]
    tt_fail = [p for p in allposts if p.get("platform") == "tiktok" and p.get("state") == "failed" and p.get("date", "") >= d]
    if not bad and not buf_bad and not tt_fail and not st.get("escalations"):
        L.append("- Nenhuma.")
    if buf_bad:
        L.append(f"- ⚠️ Reserva incompleta: {len(buf_bad)} de {len(rows)} dias ainda sem os 5 vídeos agendados ("
                 + ", ".join(dt.date.fromisoformat(r['date']).strftime('%d/%m') for r in buf_bad)
                 + "). A produção está completando, até 3 dias por rodada.")
    for p in tt_fail:
        L.append(f"- TikTok {dt.date.fromisoformat(p['date']).strftime('%d/%m')} vídeo {p['slot']}: Zernio falhou ({str(p.get('error',''))[:120]})")
    for s in bad:
        L.append(f"- {s['label']}: {s['detail']}" + (f" (tentativas do gerente: {s['retries']}/{MAX_RETRIES})" if s["retries"] else ""))
    for s in SLOTS:
        q = qa.get(s)
        if q and q.get("status") != "pass" and q.get("reasons") and s not in miss_of(c["steps"], "videos"):
            L.append(f"  - vídeo {s} reprovado: {str(q['reasons'][0])[:140]}")
    for name, why in (st.get("escalations") or {}).items():
        L.append(f"- ⚠️ Precisa de você ({name}): {why}")
    L.append("")

    # auditor do canal (monetização)
    try:
        import subprocess
        out = subprocess.run([sys.executable, str(A / "auditor-do-canal/auditor.py"), "summary"], capture_output=True,
                             text=True, timeout=60, cwd=str(A / "auditor-do-canal")).stdout.strip()
        if out:
            L += ["**Monetização (Auditor do Canal)**", out, ""]
    except Exception:
        pass

    # TikTok automático (Zernio)
    L.append("**TikTok (automático via Zernio)**")
    win = sorted({d} | {r["date"] for r in rows})
    tt = [p for p in allposts if p.get("platform") == "tiktok" and p.get("date") in win]
    if not tt:
        L.append("- Nenhum vídeo na fila do TikTok ainda.")
    for day in win:
        ps = [p for p in tt if p.get("date") == day]
        if not ps:
            continue
        pub = sum(p.get("state") == "published" for p in ps)
        now = dt.datetime.now(dt.timezone.utc)
        late = sum(p.get("state") == "scheduled" and (parse_ts(p.get("publish_at_utc")) or now) < now for p in ps)
        sch = sum(p.get("state") == "scheduled" for p in ps) - late
        fail = [p["slot"] for p in ps if p.get("state") == "failed"]
        nxt = min((p["publish_at_utc"] for p in ps if p.get("state") == "scheduled" and p.get("publish_at_utc")), default=None)
        L.append(f"- {dt.date.fromisoformat(day).strftime('%d/%m')}: {pub} publicados, {sch} agendados" + (f", {late} aguardando confirmação" if late else "")
                 + (f" (próximo {brt(nxt)})" if nxt else "") + (f", ⚠️ falhou: vídeos {fail}" if fail else ""))
    L.append("")

    text = "\n".join(L).rstrip() + "\n"
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / f"{d}.md").write_text(text)
    return text


# ---------------------------------------------------------------- CLI
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "retry", "escalate", "report", "mark-delivered", "status", "office", "buffer"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--date", default=today())
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    d = a.date

    if a.cmd in ("check", "status"):
        c = check(d)
        if a.json:
            print(json.dumps(c, ensure_ascii=False, indent=1))
            return
        print(f"# {d}  completo={c['complete']}  rodando_agora={c['active']} (parado há {c['idle_minutes']} min)")
        for s in c["steps"]:
            mark = "ok " if s["ok"] else ("!! " if s["blocking"] else "-- ")
            extra = f"  tentativas {s['retries']}/{MAX_RETRIES}" if s["retries"] else ""
            extra += "  ESCALADO" if s["escalated"] else ""
            print(f"{mark}{s['label']:<26} {s['detail']}{extra}")
            if not s["ok"]:
                print(f"     conserto: {s['fix'].replace(' D', ' ' + d)}" + ("  [precisa da sessão]" if s["needs_session"] else ""))
        st = load_state(d)
        print(f"relatório entregue: {st.get('report_delivered')}")
    elif a.cmd == "retry":
        if not a.args:
            sys.exit("uso: retry STEP")
        st = load_state(d)
        n = st["retries"].get(a.args[0], 0)
        if n >= MAX_RETRIES:
            print(f"LIMITE: {a.args[0]} já teve {n} tentativas hoje. Escale se ainda estiver quebrado.")
            sys.exit(2)
        st["retries"][a.args[0]] = n + 1
        st["log"].append({"t": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "retry": a.args[0]})
        save_state(d, st)
        print(f"tentativa {n+1}/{MAX_RETRIES} de {a.args[0]} registrada")
    elif a.cmd == "escalate":
        if len(a.args) < 2:
            sys.exit('uso: escalate STEP "motivo"')
        st = load_state(d)
        st["escalations"][a.args[0]] = a.args[1]
        save_state(d, st)
        print("escalado")
    elif a.cmd == "buffer":
        for r in buffer_rows():
            print(f"{r['date']}  {'ok' if r.get('complete') else 'INCOMPLETO'}  qa_pass={r.get('qa_pass')} youtube={r.get('youtube_scheduled')}")
    elif a.cmd == "report":
        print(report(d))
    elif a.cmd == "office":
        # status do Gerente no escritório isométrico: office STATE "tarefa"
        od = ROOT / "escritorio" / "overrides"
        od.mkdir(parents=True, exist_ok=True)
        until = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2)).isoformat(timespec="seconds")
        (od / "gerente.json").write_text(json.dumps({"state": a.args[0] if a.args else "trabalhando",
            "task": a.args[1] if len(a.args) > 1 else "", "until": until}, ensure_ascii=False))
        sp = ROOT / "escritorio" / "status.py"
        if sp.exists():
            import subprocess
            subprocess.run([sys.executable, str(sp)], cwd=str(ROOT.parent), capture_output=True, timeout=120)
        print("ok")
    elif a.cmd == "mark-delivered":
        st = load_state(d)
        st["report_delivered"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        save_state(d, st)
        print("ok")


if __name__ == "__main__":
    main()
