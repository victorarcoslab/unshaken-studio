#!/usr/bin/env python3
"""Office status: what each agent is doing right now.

Reads only what the agents already write (handoffs, manifests, QA, posts) and writes
agentes/escritorio/status.json, which the isometric office artifact reads live.
Run it after every pipeline step (cheap, no network, never fails the pipeline):

    python agentes/escritorio/status.py            # today (UTC)
    python agentes/escritorio/status.py --date 2026-11-27

Optional override per agent (e.g. the Manager, or an agent mid-task):
    agentes/escritorio/overrides/<agent_id>.json  {"state": "trabalhando", "task": "...", "until": "<ISO>"}
States: trabalhando | concluido | aguardando | bloqueado | folga
"""
import argparse, json, os, sys, time
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # agentes/
OUT = ROOT / "escritorio" / "status.json"
OVR = ROOT / "escritorio" / "overrides"
ACTIVE_SEC = 15 * 60                                   # a file touched this recently = still working
N = 5


def load(p):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return None


def newest(paths):
    ts = [p.stat().st_mtime for p in paths if p.exists()]
    return max(ts) if ts else None


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="seconds") if t else None


def recent(t):
    return bool(t) and time.time() - t < ACTIVE_SEC


def S(state, task, progress=None, t=None, detail=None):
    return {"state": state, "task": task, "progress": progress, "updated_at": iso(t), "detail": detail}


def trend(d):
    f = ROOT / "cacador-de-tendencias/data/handoff" / f"{d}.json"
    snaps = sorted((ROOT / "cacador-de-tendencias/data/snapshots").glob("*.json"))
    h = load(f)
    if h:
        n = len(h.get("topics", []))
        t = newest([f] + snaps[-1:])
        if recent(newest(snaps[-1:])) and newest(snaps[-1:]) > f.stat().st_mtime:
            return S("trabalhando", "Coletando tendências extras no YouTube", f"{n}/{N}", t)
        return S("concluido", f"{n} temas do dia escolhidos", f"{n}/{N}", t)
    t = newest(snaps[-1:])
    if recent(t):
        return S("trabalhando", "Garimpando tendências no YouTube", None, t)
    return S("aguardando", "Esperando a rodada diária (7:17 Brasília)", None, t)


def scripts(d):
    f = ROOT / "roteirista/data/scripts" / f"{d}.json"
    j = load(f)
    if not j:
        drafts = list((ROOT / "roteirista/drafts").glob(f"{d}*"))
        t = newest(drafts)
        if recent(t):
            return S("trabalhando", "Escrevendo os roteiros do dia", f"{len(drafts)}/{N}", t)
        has_topics = (ROOT / "cacador-de-tendencias/data/handoff" / f"{d}.json").exists()
        return S("aguardando", "Esperando os temas do Caçador" if not has_topics else "Pronto para escrever", f"0/{N}", t)
    sc = j.get("scripts", [])
    ready = sum(1 for s in sc if s.get("status") == "ready")
    t = f.stat().st_mtime
    if ready >= N:
        return S("concluido", f"{ready} roteiros prontos (60–90 s)", f"{ready}/{N}", t)
    return S("trabalhando" if recent(t) else "aguardando", f"Roteiro {ready + 1} de {N}", f"{ready}/{N}", t)


def narration(d):
    f = ROOT / "narrador/data/audio" / d / "manifest.json"
    j = load(f)
    if not j:
        key = os.environ.get("ELEVENLABS_API_KEY") or (ROOT / "narrador/.env").exists()
        if not key:
            return S("bloqueado", "Sem chave do ElevenLabs", f"0/{N}")
        return S("aguardando", "Esperando os roteiros", f"0/{N}")
    items = j.get("items", [])
    ready = sum(1 for i in items if i.get("status") == "ready")
    t = newest([f] + list(f.parent.glob("*.mp3")))
    if ready >= N:
        return S("concluido", f"{ready} narrações gravadas (voz Brian)", f"{ready}/{N}", t)
    return S("trabalhando" if recent(t) else "aguardando", f"Gravando narração {ready + 1}", f"{ready}/{N}", t)


def videos(d):
    vdir = ROOT / "criador-de-videos/data/videos" / d
    j = load(vdir / "manifest.json") or {}
    ready = {i["slot"] for i in j.get("items", []) if i.get("status") == "ready"}
    files = list(vdir.glob("*")) if vdir.exists() else []
    t = newest(files)
    plans = len(list(vdir.glob("slot-*.plan.json"))) if vdir.exists() else 0
    if len(ready) >= N:
        log = ROOT / "criador-de-videos/CHANGELOG.md"
        if recent(newest([log])):
            return S("trabalhando", "Melhorando o próprio estilo (IMPROVE)", f"{N}/{N}", newest([log]))
        return S("concluido", f"{N} vídeos renderizados", f"{N}/{N}", t)
    if recent(t):
        busy = max(files, key=lambda p: p.stat().st_mtime).name.split(".")[0]
        slot = busy.replace("slot-", "") if busy.startswith("slot-") else None
        what = f"Renderizando o vídeo {slot} no Blender" if slot else "Montando os vídeos"
        return S("trabalhando", what, f"{len(ready)}/{N}", t)
    if not (ROOT / "narrador/data/audio" / d / "manifest.json").exists():
        return S("aguardando", "Esperando as narrações", f"{len(ready)}/{N}", t)
    if plans:
        return S("aguardando", "Pausado entre renders", f"{len(ready)}/{N}", t)
    return S("aguardando", "Pronto para montar as cenas", f"{len(ready)}/{N}", t)


CLAIMS = ROOT / "criador-de-videos/data/claims"
WORKER2 = "criador-2"     # o segundo criador (tarefa agendada própria); qualquer outro nome = Criador 1


def live_claims():
    """Reservas vivas de render (criador-de-videos/claims.py): [(worker, data, slot, mtime)]."""
    out = []
    for f in CLAIMS.glob("20*/slot-*.json"):
        try:
            j = load(f) or {}
            last = max(f.stat().st_mtime, float(j.get("beat") or 0))
            if time.time() - last > 20 * 60:
                continue
            out.append((j.get("worker", "?"), f.parent.name, int(f.stem.split("-")[1]), last))
        except Exception:
            continue
    return out


def _render_task(c):
    w, d, slot, t = c
    return S("trabalhando", f"Renderizando o vídeo {slot} de {d[8:10]}/{d[5:7]} no Blender", None, t)


def videos1(d):
    mine = [c for c in live_claims() if c[0] != WORKER2]
    if mine:
        return _render_task(max(mine, key=lambda c: c[3]))
    st = videos(d)
    other = [c for c in live_claims() if c[0] == WORKER2]
    if st["state"] == "trabalhando" and other and st["task"].startswith("Renderizando"):
        return S("aguardando", "Criador 2 está renderizando; esperando a próxima rodada", st["progress"], st["updated_at"] and time.time())
    return st


def videos2(d):
    mine = [c for c in live_claims() if c[0] == WORKER2]
    if mine:
        return _render_task(max(mine, key=lambda c: c[3]))
    try:
        sys.path.insert(0, str(ROOT / "criador-de-videos"))
        import claims
        rows = claims.pending(claims.window_dates())
    except Exception as e:
        return S("aguardando", "Esperando a próxima rodada (a cada 2 h)", None, None, [str(e)[:120]])
    free = [r for r in rows if r[2] == "free"]
    if free:
        return S("aguardando", f"{len(free)} vídeo(s) na fila; começa na próxima rodada (a cada 2 h)", None, time.time())
    busy = [r for r in rows if r[2].startswith("busy")]
    if busy:
        return S("aguardando", "Criador 1 está com os vídeos restantes", None, time.time())
    return S("concluido", "Fila de renders vazia: buffer em dia", None, time.time())


def seo(d):
    f = ROOT / "rei-do-seo/data/seo" / f"{d}.json"
    j = load(f)
    if not j:
        t = newest(list((ROOT / "rei-do-seo/drafts").glob(f"{d}*")))
        if recent(t):
            return S("trabalhando", "Criando títulos e tags", None, t)
        return S("aguardando", "Esperando os roteiros", f"0/{N}", t)
    items = j.get("items", [])
    ready = sum(1 for i in items if i.get("status") == "ready")
    t = f.stat().st_mtime
    review = sum(1 for i in items if i.get("status") == "needs_review")
    if ready >= N:
        return S("concluido", f"{ready} títulos, descrições e tags", f"{ready}/{N}", t)
    if review:
        return S("trabalhando", f"Revisando {review} SEO a pedido da Qualidade", f"{ready}/{N}", t)
    return S("trabalhando" if recent(t) else "aguardando", "Otimizando títulos", f"{ready}/{N}", t)


def qa(d):
    f = ROOT / "qualidade/data/qa" / f"{d}.json"
    j = load(f)
    if not j:
        return S("aguardando", "Esperando vídeos para revisar", f"0/{N}")
    items = j.get("items", [])
    ok = [i["slot"] for i in items if i.get("status") == "pass"]
    bad = [i for i in items if i.get("status") not in ("pass",)]
    t = newest([f] + list((ROOT / "qualidade/data/qa" / d).glob("*")))
    vids = load(ROOT / "criador-de-videos/data/videos" / d / "manifest.json") or {}
    rendered = {i["slot"] for i in vids.get("items", []) if i.get("status") == "ready"}
    waiting = [i["slot"] for i in bad if i["slot"] not in rendered]
    detail = []
    for i in bad:
        who = i.get("responsible") or ""
        if isinstance(who, list):
            who = ", ".join(who)
        who = ", ".join(ROLE.get(w.strip(), w.strip()) for w in who.split(",") if w.strip())
        detail.append(f"vídeo {i['slot']}: refazer com {who}" if who else f"vídeo {i['slot']}: em revisão")
    if len(ok) >= N:
        return S("concluido", f"{N} vídeos aprovados", f"{len(ok)}/{N}", t)
    if recent(t):
        return S("trabalhando", "Revisando vídeos", f"{len(ok)}/{N}", t, detail[:5])
    if waiting and len(waiting) == len(bad):
        return S("aguardando", f"{len(ok)} aprovado(s), esperando {len(waiting)} vídeo(s)", f"{len(ok)}/{N}", t, detail[:5])
    return S("aguardando", f"{len(ok)} aprovado(s), {len(bad)} em refação", f"{len(ok)}/{N}", t, detail[:5])


QA_CLAIMS = ROOT / "qualidade/data/claims"


def _qa_claims(worker):
    out = []
    for f in QA_CLAIMS.glob("20*/slot-*.json"):
        try:
            if time.time() - f.stat().st_mtime > 30 * 60:
                continue
            j = load(f) or {}
            if j.get("worker") == worker:
                out.append((f.parent.name, int(f.stem.split("-")[1]), f.stat().st_mtime))
        except Exception:
            continue
    return out


def qa2(d):
    """QA 2: dupla do Criador 2 (qualidade/QA_2.md). Revisa logo depois do render, com reserva por vídeo."""
    live = _qa_claims("qa-2")
    if live:
        dd, slot, t = max(live, key=lambda c: c[2])
        return S("trabalhando", f"Revisando o vídeo {slot} de {dd[8:10]}/{dd[5:7]} (do Criador 2)", None, t)
    today = datetime.now(timezone.utc).date()
    ok = bad = 0
    last = None
    for i in range(0, 8):
        day = (today + timedelta(days=i)).isoformat()
        f = ROOT / "qualidade/data/qa" / f"{day}.json"
        for it in (load(f) or {}).get("items", []):
            if (it.get("reviewed_by") or (it.get("verdict") or {}).get("reviewer")) == "qa-2":
                ok += it.get("status") == "pass"
                bad += it.get("status") == "needs_review"
                last = f.stat().st_mtime
    try:
        sys.path.insert(0, str(ROOT / "qualidade"))
        import qa as _qa
        q = _qa.queue("criador-2")
    except Exception as e:
        q = []
    detail = [f"Aprovados: {ok} · reprovados: {bad} (próximos 7 dias)"]
    mine = [r for r in q if r[2] == "criador-2"]
    if mine:
        return S("aguardando", f"{len(mine)} vídeo(s) do Criador 2 na fila; revisa na próxima rodada (a cada 2 h)", None, time.time(), detail)
    if any(c[0] == WORKER2 for c in live_claims()):
        return S("aguardando", "Esperando o Criador 2 terminar o render", None, time.time(), detail)
    return S("concluido" if ok else "aguardando",
             f"{ok} vídeo(s) aprovado(s) nos próximos 7 dias" if ok else "Esperando vídeos do Criador 2", None, last, detail)


def revisor(d):
    """Revisor Geral (revisor-geral/REVISOR.md): revisão final de todos os vídeos do canal 1."""
    base = ROOT / "revisor-geral/data"
    live = []
    for f in (base / "claims").glob("20*/slot-*.json"):
        try:
            if time.time() - f.stat().st_mtime < 30 * 60:
                live.append((f.parent.name, int(f.stem.split("-")[1]), f.stat().st_mtime))
        except Exception:
            continue
    today = datetime.now(timezone.utc).date()
    ok = bad = 0
    last = None
    for i in range(0, 8):
        f = base / "reviews" / f"{(today + timedelta(days=i)).isoformat()}.json"
        for it in (load(f) or {}).get("items", []):
            ok += it.get("result") == "pass"
            bad += it.get("result") == "fail"
            last = f.stat().st_mtime
    try:
        sys.path.insert(0, str(ROOT / "revisor-geral"))
        import revisor as _rv
        q = _rv.queue()
    except Exception:
        q = []
    detail = [f"Revisão final: {ok} aprovado(s), {bad} devolvido(s) (hoje a +7 dias)"]
    if live:
        dd, slot, t = max(live, key=lambda c: c[2])
        return S("trabalhando", f"Revisão final do vídeo {slot} de {dd[8:10]}/{dd[5:7]}", None, t, detail)
    if q:
        return S("aguardando", f"{len(q)} vídeo(s) aprovados pelo QA na fila da revisão final (a cada 2 h)", None, last, detail)
    return S("concluido" if ok else "aguardando",
             f"Todos os {ok} vídeos dos próximos dias revisados" if ok else "Esperando vídeos aprovados pelo QA", None, last, detail)


def publisher(d):
    f = ROOT / "publicador/data/posts.json"
    posts = [p for p in (load(f) or []) if p.get("date") == d]
    t = newest([f])
    if not posts:
        return S("aguardando", "Esperando vídeos aprovados", f"0/{N}", t)
    yt = [p for p in posts if p["platform"] == "youtube"]
    tk = [p for p in posts if p["platform"] == "tiktok"]
    PT = {"scheduled": "agendado", "published": "publicado", "queued": "na fila", "failed": "falhou", "uploaded": "enviado"}
    sched = [p for p in yt if p.get("state") == "scheduled"]
    detail = []
    for p in sorted(yt, key=lambda p: p.get("publish_at_utc") or ""):
        hhmm = (p.get("local_time") or "")[11:16]
        detail.append(f"YouTube vídeo {p['slot']}: {PT.get(p.get('state'), p.get('state'))} {hhmm} NY".strip())
    for p in tk:
        detail.append(f"TikTok vídeo {p['slot']}: {PT.get(p.get('state'), p.get('state'))}")
    n = len({p["slot"] for p in posts})
    task = f"{n} vídeo(s) na fila" + (f", {len(sched)} agendado(s) no YouTube" if sched else "")
    state = "trabalhando" if recent(t) else ("concluido" if n >= N else "aguardando")
    return S(state, task, f"{n}/{N}", t, detail[:6])


def analyst(d):
    rep = ROOT / "analista-de-desempenho/data/reports" / f"{d}.md"
    t = newest([rep, ROOT / "analista-de-desempenho/data/learnings.json"])
    m = load(ROOT / "analista-de-desempenho/data/metrics.json")
    if not m:
        return S("aguardando", "Esperando os primeiros vídeos medidos (24 h)", None, t)
    if rep.exists():
        return S("concluido", "Lições do dia enviadas aos agentes", None, t)
    return S("trabalhando" if recent(t) else "aguardando", "Analisando métricas", None, t)


def series(d):
    """Criador de Séries (agente 11): transforma vídeos que foram bem em Parte 2, 3, 4."""
    f = ROOT / "criador-de-series/data/series.json"
    j = load(f)
    t = f.stat().st_mtime if f.exists() else None
    if not j or not j.get("series"):
        return S("aguardando", "Esperando um vídeo ir bem (2x a média do canal) para abrir a Parte 2", None, t)
    parts = [(se, p) for se in j["series"] for p in se["parts"] if p["part"] > 1]
    need = [x for x in parts if x[1]["state"] in ("needs_brief", "briefed")]
    placed = [x for x in parts if x[1]["state"] in ("placed", "scripted")]
    detail = [f"{se['title'][:48]}: Parte {p['part']} " + {"needs_brief": "em criação", "briefed": "pronta, buscando data",
              "placed": f"na gaveta ({p.get('date', '')[8:10]}/{p.get('date', '')[5:7]}) com o Roteirista",
              "scripted": "roteiro pronto", "published": "publicada", "dropped": "parada"}.get(p["state"], p["state"])
              for se, p in parts[-6:]]
    if need:
        return S("trabalhando", f"Criando a Parte {need[0][1]['part']} de \"{need[0][0]['title'][:40]}\"", None, t, detail)
    if placed:
        return S("concluido", f"{len(placed)} sequência(s) entregue(s) ao Roteirista", None, t, detail)
    return S("aguardando", f"{len(j['series'])} série(s); esperando o próximo vídeo que for bem", None, t, detail)


def auditor(d):
    """Auditor do Canal (agente 12): monetização YouTube/TikTok, semanal + checagem rápida dos vídeos novos."""
    base = ROOT / "auditor-do-canal/data"
    audits = sorted((base / "audits").glob("*.json"))
    checks = sorted((base / "checks").glob("*.json"))
    t = newest(audits[-1:] + checks[-1:] + [base / "orders.json"])
    orders = load(base / "orders.json") or {}
    op = [o for o in orders.values() if o.get("state") == "open"]
    blocks = [o for o in op if o.get("severity") == "block"]
    a = load(audits[-1]) if audits else None
    detail = []
    if a:
        pr = (a.get("progress") or {}).get("youtube_ads") or {}
        subs, sv = (pr.get("subs") or [None])[0], (pr.get("shorts_views_90d") or [None])[0]
        detail.append(f"Risco de monetização: {a.get('risk')}")
        detail.append(f"YouTube: {subs}/1000 inscritos · {sv}/10M views de Shorts (90 d)")
    detail += [f"{o.get('agent')}: {o.get('rule')}" for o in op[:3]]
    if recent(t):
        return S("trabalhando", "Auditando o canal (regras de monetização)", None, t, detail)
    if not a:
        return S("aguardando", "Primeira auditoria do canal ainda não rodou", None, t, detail)
    if blocks:
        return S("concluido", f"{len(blocks)} correção(ões) pedidas aos agentes", None, t, detail)
    return S("concluido", f"Canal auditado: risco {a.get('risk')}", None, t, detail)


def manager(d, agents):
    states = [a["state"] for a in agents.values()]
    rep = None
    for cand in (ROOT / "gerente/data/relatorios" / f"{d}.md", ROOT / "gerente/relatorios" / f"{d}.md"):
        if cand.exists():
            rep = cand
    work = [k for k, a in agents.items() if a["state"] == "trabalhando"]
    blocked = [k for k, a in agents.items() if a["state"] == "bloqueado"]
    if blocked:
        return S("trabalhando", f"Resolvendo bloqueio: {', '.join(NAMES[b] for b in blocked)}", None, time.time())
    if work:
        return S("trabalhando", f"Acompanhando {', '.join(NAMES[w] for w in work)}", None, time.time())
    if rep:
        return S("concluido", "Relatório do dia entregue", None, rep.stat().st_mtime)
    if all(s == "concluido" for s in states):
        return S("trabalhando", "Fechando o relatório do dia", None, time.time())
    return S("aguardando", "Supervisionando o pipeline", None, time.time())


ROLE = {"video_creator": "Criador", "narrator": "Narrador", "scriptwriter": "Roteirista", "seo_king": "Rei do SEO"}
NAMES = {"cacador": "Caçador", "roteirista": "Roteirista", "narrador": "Narrador", "criador": "Criador 1", "criador2": "Criador 2",
         "seo": "Rei do SEO", "qualidade": "Qualidade 1", "qualidade2": "Qualidade 2", "revisor": "Revisor Geral", "publicador": "Publicador", "analista": "Analista", "series": "Criador de Séries", "auditor": "Auditor do Canal",
         "gerente": "Gerente"}


def apply_override(aid, st):
    o = load(OVR / f"{aid}.json")
    if not o:
        return st
    until = o.get("until")
    if until:
        try:
            if datetime.fromisoformat(until.replace("Z", "+00:00")) < datetime.now(timezone.utc):
                return st
        except Exception:
            pass
    for k in ("state", "task", "progress", "detail"):
        if k in o:
            st[k] = o[k]
    st["updated_at"] = o.get("updated_at") or iso(time.time())
    return st


DRAWER_DAYS = 10   # same as buffer.py: Hunter + Scriptwriter keep topics/scripts ready up to today+10


def drawer(aid, st):
    """Gaveta (the owner 2026-11-28): Caçador e Roteirista trabalham sempre à frente. Mostra a gaveta."""
    sys.path.insert(0, str(ROOT))
    import buffer
    rows = buffer.drawer()
    key = "topics" if aid == "cacador" else "scripts"
    days = 0
    for r in rows:
        if r[key] < N:
            break
        days += 1
    nxt = next((r for r in rows if r[key] < N), None)
    word = "temas" if aid == "cacador" else "roteiros"
    detail = [f"Gaveta: {days}/{DRAWER_DAYS} dias de {word} prontos"]
    if st["state"] == "trabalhando":
        st["detail"] = (st.get("detail") or []) + detail
        return st
    if nxt:
        dd = nxt["date"][8:10] + "/" + nxt["date"][5:7]
        task = (f"Enchendo a gaveta: {word} de {dd}" + (f" ({nxt[key]}/{N})" if nxt[key] else ""))
        return S("trabalhando", task, f"{days}/{DRAWER_DAYS} dias", time.time(), detail)
    return S("trabalhando", f"Gaveta cheia ({DRAWER_DAYS} dias); " +
             ("vigiando tendências novas" if aid == "cacador" else "revisando pedidos da Qualidade"),
             f"{days}/{DRAWER_DAYS} dias", time.time(), detail)


def build(d):
    agents = {}
    for aid, fn in (("cacador", trend), ("roteirista", scripts), ("narrador", narration), ("criador", videos1), ("criador2", videos2),
                    ("seo", seo), ("qualidade", qa), ("qualidade2", qa2), ("revisor", revisor), ("publicador", publisher), ("analista", analyst), ("series", series), ("auditor", auditor)):
        try:
            agents[aid] = fn(d)
            if aid in ("cacador", "roteirista"):
                agents[aid] = drawer(aid, agents[aid])
        except Exception as e:  # never break the pipeline
            agents[aid] = S("aguardando", "Status indisponível", None, None, [str(e)[:120]])
        agents[aid] = apply_override(aid, agents[aid])
    agents["gerente"] = apply_override("gerente", manager(d, agents))
    return {"schema_version": "1.0", "date": d, "generated_at": iso(time.time()), "agents": agents}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    ap.add_argument("--print", action="store_true")
    a = ap.parse_args()
    data = build(a.date)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    tmp.replace(OUT)
    if a.print:
        print(json.dumps(data, ensure_ascii=False, indent=1))
    else:
        for k, v in data["agents"].items():
            print(f"{NAMES[k]:<12} {v['state']:<12} {v['task']}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("office status failed (ignored):", e, file=sys.stderr)
