"""Orquestrador do GitHub Actions: o mesmo PIPELINE.md, sem sessão do Claude.

    python nuvem/run.py daily     # buffer de 7 dias: temas..publicação para até MAX_DATES datas
    python nuvem/run.py drawer    # gaveta: temas + roteiros até hoje+10
    python nuvem/run.py tick      # coleta + publicação das 3x por dia
    python nuvem/run.py revisor   # fila do Revisor Geral

DRY_RUN=1 faz tudo menos o Publicador (para testar sem postar nada).
Cada passo que falha não derruba a rodada: vira alerta (nuvem/data/alertas.jsonl) e segue.
"""
from __future__ import annotations
import datetime as dt, json, os, shutil, subprocess, sys, time, traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import agent  # noqa: E402
from agent import sh, alert  # noqa: E402

DRY = os.environ.get("DRY_RUN") == "1"
MAX_DATES = int(os.environ.get("MAX_DATES", "1"))
TODAY = dt.datetime.utcnow().date().isoformat()


def step(name, fn, *a):
    print(f"\n===== {name} {' '.join(map(str, a))}", flush=True)
    t0 = time.time()
    try:
        r = fn(*a)
        if isinstance(r, tuple) and r[0] != 0:
            alert(name, r[1][-1500:], a[0] if a else None)
        elif isinstance(r, tuple):
            print(r[1][-1500:])
    except Exception:
        alert(name, traceback.format_exc()[-1500:], a[0] if a else None)
    print(f"----- {name}: {time.time() - t0:.0f}s", flush=True)


def narrate(day: str):
    """Só narra o que falta (slot sem áudio pronto ou com roteiro trocado): a voz custa ~1,5 min por vídeo."""
    sf = agent.AG / f"roteirista/data/scripts/{day}.json"
    mf = agent.AG / f"narrador/data/audio/{day}/manifest.json"
    if not sf.exists():
        return 1, "sem roteiros"
    have = {i["slot"]: i for i in json.loads(mf.read_text()).get("items", [])} if mf.exists() else {}
    need = [str(s["slot"]) for s in json.loads(sf.read_text())["scripts"]
            if (have.get(s["slot"]) or {}).get("status") != "ready"
            or have[s["slot"]].get("title") != s.get("title")
            or not (mf.parent / have[s["slot"]].get("audio", "x")).exists()]
    if not need:
        return 0, "narração: nada a fazer"
    return sh(["narrator.py", "run", "--date", day, "--slots", *need], "narrador", 3600)


def render(day: str):
    """Dois criadores ao mesmo tempo (o runner tem 2 núcleos e o motor usa 1): as reservas por slot evitam repetição."""
    env = {**os.environ, "VIDEO_ENGINE": os.environ.get("VIDEO_ENGINE", "traco")}
    ps = [subprocess.Popen([sys.executable, "video_creator.py", "--worker", w, "--date", day],
                           cwd=agent.AG / "criador-de-videos", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
          for w in ("criador-1", "criador-2")]
    outs = [p.communicate(timeout=5400)[0] for p in ps]
    txt = "\n".join("\n".join(l for l in o.splitlines() if "[anim]" not in l)[-1200:] for o in outs)
    return (0 if all(p.returncode == 0 for p in ps) else 1), txt


def preview(day: str):
    """Modo teste: guarda 1 folha de contato por vídeo no git (pequena) para o Claude conferir a qualidade."""
    out = agent.AG / "nuvem/preview"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for it in agent._qa_items(day):
        for i, p in enumerate(it.get("contact_sheets", [])[:2]):
            if Path(p).exists():
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", p, "-vf", "scale=1100:-1", "-q:v", "6",
                                str(out / f"{day}-slot{it['slot']}-{i}.jpg")])


def produce(day: str):
    if not any((agent.AG / "criador-de-videos/assets/music").glob("*.wav")):
        step("music", lambda: sh(["assets/gen_music.py"], "criador-de-videos", 1800))
    step("trends", agent.trends, day)
    step("scripts", agent.scripts, day)
    step("narrator", narrate, day)
    vdir = agent.AG / f"criador-de-videos/data/videos/{day}"
    if len(list(vdir.glob("slot-[0-9].json"))) < 5:      # tudo já renderizado: não redesenha (gastaria Gemini à toa)
        step("plan-only", lambda d: sh(["video_creator.py", "--date", d, "--plan-only"], "criador-de-videos"), day)
        step("plans", agent.plans, day)
    step("render", render, day)
    step("seo", agent.seo, day)
    step("covers", lambda d: sh(["covers.py", "--date", d], "criador-de-videos"), day)
    step("qa", agent.qa, day)          # inclui as refações (roteiro/narração/cena/SEO) e a nova checagem
    step("covers", lambda d: sh(["covers.py", "--date", d], "criador-de-videos"), day)
    if DRY:
        step("preview", preview, day)


def publish(day: str):
    if DRY:
        return print(f"DRY_RUN: Publicador pulado para {day}")
    step("publisher", lambda d: sh(["publisher.py", "run", "--date", d], "publicador", 3600), day)


def drawer(n: int = 1):
    step("collect", lambda: sh(["trend_hunter.py", "collect"], "cacador-de-tendencias"))
    for _ in range(n):
        _, d = sh(["buffer.py", "drawer-next"], ".")
        d = d.strip().splitlines()[0] if d.strip() else ""
        if not d:
            break
        step("trends", agent.trends, d)
        step("scripts", agent.scripts, d)


def daily():
    step("analyst", lambda: sh(["analyst.py", "run"], "analista-de-desempenho"))
    step("series", lambda: sh(["series.py", "run"], "criador-de-series"))
    step("collect", lambda: sh(["trend_hunter.py", "collect"], "cacador-de-tendencias"))
    for _ in range(MAX_DATES):
        _, day = sh(["buffer.py", "next"], ".")
        day = day.strip().splitlines()[0] if day.strip() else ""
        if not day:
            break
        produce(day)
        step("revisor", agent.revisor)
        publish(day)
    publish(TODAY)
    drawer(1)                          # a gaveta roda junto (uma rodada a menos por dia = menos minutos)
    step("buffer", lambda: sh(["buffer.py"], "."))
    sh(["status.py"], "escritorio")


def restyle(day: str):
    """Refaz os vídeos de um dia JÁ agendado no estilo atual (roteiro, voz e SEO ficam). Só troca no ar os slots
    cuja versão nova passou no QA e no Revisor: o antigo sai do agendamento (privado/cancelado) e o novo entra na vaga."""
    A = agent.AG
    vdir = A / f"criador-de-videos/data/videos/{day}"
    shutil.rmtree(vdir, ignore_errors=True)
    for f in (A / f"qualidade/data/qa/{day}.json", A / f"revisor-geral/data/reviews/{day}.json"):
        f.unlink(missing_ok=True)
    hf = A / "qualidade/data/history.json"
    if hf.exists():
        h = json.loads(hf.read_text())
        if isinstance(h, list):
            hf.write_text(json.dumps([x for x in h if x.get("date") != day], ensure_ascii=False, indent=1))
    for c in (A / "criador-de-videos/data/claims").glob(f"{day}*"):
        c.unlink(missing_ok=True)
    produce(day)
    step("revisor", agent.revisor)
    rv = A / f"revisor-geral/data/reviews/{day}.json"
    items = (json.loads(rv.read_text()).get("items") or []) if rv.exists() else []
    good = sorted(int(i["slot"]) for i in items if i.get("result") == "pass")
    print(f"[restyle] {day}: aprovados no Revisor {good}; itens {[(i.get('slot'), i.get('result')) for i in items]}", flush=True)
    if len(good) < 5:
        alert("restyle", f"{day}: só {good} passaram na versão nova; os outros continuam agendados na versão antiga", day)
    if DRY or not good:
        return
    for n in good:
        step("pull", lambda d, n=n: sh(["publisher.py", "pull", "--date", d, "--slot", str(n), "--reason",
                                        "estilo reprovado pelo dono; refeito no estilo novo"], "publicador"), day)
    step("publisher", lambda d: sh(["publisher.py", "run", "--date", d] + [x for n in good for x in ("--slot", str(n))],
                                   "publicador", 3600), day)
    step("buffer", lambda: sh(["buffer.py"], "."))
    sh(["status.py"], "escritorio")


def ttfill():
    """Dias já agendados no YouTube antes de o TikTok existir: refaz a mídia que a nuvem descartou (mesmo roteiro e plano),
    passa de novo por QA e Revisor e agenda só o que falta (o YouTube já agendado é pulado pelo Publicador)."""
    for day in [d.strip() for d in os.environ.get("TTFILL_DAYS", "").split(",") if d.strip()]:
        for c in (agent.AG / "criador-de-videos/data/claims").glob(f"{day}*"):
            c.unlink(missing_ok=True)
        (agent.AG / f"publicador/tiktok-manual/{day}/kit.json").unlink(missing_ok=True)   # kit manual de quando não havia conta
        produce(day)
        step("revisor", agent.revisor)
        publish(day)
    step("buffer", lambda: sh(["buffer.py"], "."))


def tick():
    step("collect", lambda: sh(["trend_hunter.py", "collect"], "cacador-de-tendencias"))
    if not DRY:
        step("publisher-tick", lambda: sh(["publisher.py", "tick"], "publicador"))
        # a cada 3 dias: título novo em todo vídeo no ar (YouTube) e nos posts agendados do TikTok (titulos.py)
        step("titulos", lambda: sh(["titulos.py", "run"], "publicador", 900))
    sh(["status.py"], "escritorio")


if __name__ == "__main__":
    if sys.argv[1] == "restyle":
        restyle(sys.argv[2])
    else:
        {"daily": daily, "drawer": drawer, "tick": tick, "ttfill": ttfill, "revisor": lambda: step("revisor", agent.revisor)}[sys.argv[1]]()
