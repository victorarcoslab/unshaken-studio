"""Publicador (agente 6): posta os vídeos prontos no YouTube Shorts e no TikTok nos horários que ele aprende.

  python publisher.py run --date AAAA-MM-DD   mede posts antigos, escolhe horários e sobe/agenda os vídeos do dia
  python publisher.py tick                   posta o que venceu no TikTok e mede visualizações (rodar a cada poucas horas)
  python publisher.py metrics                só mede
  python publisher.py status [--date D]      o que foi postado/agendado e o que pulou, e o ranking de horários
  python publisher.py auth youtube-url --client-json client_secret.json
  python publisher.py auth youtube-code "<url do localhost ou código>"
  python publisher.py auth tiktok-url | tiktok-code "<url ou código>"
  python publisher.py simulate --days 60     testa o aprendizado de horários com dados falsos (nada é postado)

Regras: nunca posta sem o "pass" do Agente de Qualidade (qualidade/qa.py) para o mesmo arquivo, nunca posta item needs_review (vídeo ou SEO), nunca posta duas vezes o mesmo arquivo, nunca posta um
vídeo cujo pacote de SEO não bate com o vídeo. Sem credenciais de uma plataforma, só pula essa plataforma.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
import random
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402
import scheduler  # noqa: E402

UTC = timezone.utc
LEDGER = C.DATA / "posts.json"
PLATFORMS = ("youtube", "tiktok")


# ---------------------------------------------------------------- armazenamento
def load_posts() -> list[dict]:
    if LEDGER.exists():
        return json.loads(LEDGER.read_text())
    return []


def save_posts(posts: list[dict]) -> None:
    C.DATA.mkdir(parents=True, exist_ok=True)
    tmp = LEDGER.with_suffix(".tmp")
    tmp.write_text(json.dumps(posts, indent=1, default=str))
    tmp.replace(LEDGER)


def set_env(updates: dict[str, str]) -> None:
    f = C.HERE / ".env"
    lines = f.read_text().splitlines() if f.exists() else []
    keys = set(updates)
    lines = [ln for ln in lines if ln.split("=", 1)[0].strip() not in keys]
    lines += [f"{k}={v}" for k, v in updates.items()]
    f.write_text("\n".join(lines) + "\n")
    os.chmod(f, 0o600)


def now_utc() -> datetime:
    return datetime.now(UTC)


def _iso(dt) -> str:
    return dt.astimezone(UTC).isoformat() if isinstance(dt, datetime) else dt


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


# ---------------------------------------------------------------- aval do Agente de Qualidade
QA_DIR = C.AGENTES / "qualidade" / "data" / "qa"


def qa_gate(day: str, slot: int, path: Path) -> tuple[bool, str]:
    """Só posta o que o Agente de Qualidade aprovou ("pass") para ESTE arquivo (sha256 igual)."""
    f = QA_DIR / f"{day}.json"
    if not f.exists():
        return False, "sem checagem de qualidade (rode qualidade/qa.py check)"
    it = next((i for i in json.loads(f.read_text()).get("items", []) if int(i.get("slot", 0)) == slot), None)
    if not it:
        return False, "slot não checado pelo QA"
    if it.get("status") != "pass":
        return False, f"{it.get('status')}: " + "; ".join(it.get("reasons", []))[:300]
    if it.get("sha256") != sha256(path):
        return False, "o vídeo mudou depois da aprovação do QA"
    return True, ""


REVIEW_DIR = C.AGENTES / "revisor-geral" / "data" / "reviews"
REVIEW_DEADLINE_DAYS = 0   # só a data de HOJE sobe sem a revisão final (the owner 2026-11-28: revisar todos)


def final_gate(day: str, slot: int, sha: str) -> tuple[bool, str]:
    """Revisor Geral (revisor-geral/revisor.py): reprovado = nunca posta; aprovado vale para ESTE arquivo.
    Sem revisão ainda: espera, exceto quando a data já está em cima (hoje / amanhã) — aí segue só com o QA."""
    f = REVIEW_DIR / f"{day}.json"
    it = None
    if f.exists():
        it = next((i for i in json.loads(f.read_text()).get("items", []) if int(i.get("slot", 0)) == slot), None)
    if it and it.get("result") and it.get("verdict_sha256") == sha:
        if it["result"] == "pass":
            return True, "ok"
        return False, f"reprovado pelo Revisor Geral: {it.get('notes', '')[:200]}"
    if (date.fromisoformat(day) - now_utc().date()).days > REVIEW_DEADLINE_DAYS:
        return False, "esperando a revisão final do Revisor Geral"
    return True, "prazo"


# ---------------------------------------------------------------- o que pode ser postado
def candidates(day: str) -> tuple[list[dict], list[str]]:
    """Junta vídeo + SEO por slot. Retorna (prontos, motivos dos que ficaram de fora)."""
    skipped = []
    vman = C.VIDEOS_DIR / day / "manifest.json"
    sfile = C.SEO_DIR / f"{day}.json"
    if not vman.exists():
        return [], [f"sem vídeos renderizados em {vman.relative_to(C.AGENTES)}"]
    if not sfile.exists():
        return [], [f"sem pacote de SEO em {sfile.relative_to(C.AGENTES)}"]
    videos = {int(i["slot"]): i for i in json.loads(vman.read_text()).get("items", [])}
    seo = {int(i["slot"]): i for i in json.loads(sfile.read_text()).get("items", [])}
    out = []
    for slot in sorted(set(videos) | set(seo)):
        v, s = videos.get(slot), seo.get(slot)
        tag = f"slot {slot}"
        if not v:
            skipped.append(f"{tag}: vídeo não renderizado")
            continue
        if not s:
            skipped.append(f"{tag}: sem SEO")
            continue
        if v.get("status") != "ready":
            notes = "; ".join(v.get("notes", [])) or v.get("status")
            skipped.append(f"{tag}: vídeo {v.get('status')} ({notes})")
            continue
        if s.get("status") != "ready" or s.get("review_notes"):
            skipped.append(f"{tag}: SEO {s.get('status')} {s.get('review_notes') or ''}".strip())
            continue
        path = C.VIDEOS_DIR / day / v.get("video", f"slot-{slot}.mp4")
        if not path.exists():
            skipped.append(f"{tag}: arquivo {path.name} não existe")
            continue
        if Path(s.get("video_file") or "").name not in ("", path.name):
            skipped.append(f"{tag}: SEO aponta para outro arquivo ({s.get('video_file')})")
            continue
        if norm(s.get("video_title_from_script")) != norm(v.get("title")):
            skipped.append(f"{tag}: SEO não bate com o vídeo (SEO: '{s.get('video_title_from_script')}', "
                           f"vídeo: '{v.get('title')}')")
            continue
        qa_ok, qa_why = qa_gate(day, slot, path)
        if not qa_ok:
            skipped.append(f"{tag}: QA {qa_why}")
            continue
        fr_ok, fr_why = final_gate(day, slot, sha256(path))
        if not fr_ok:
            skipped.append(f"{tag}: {fr_why}")
            continue
        dur = float(v.get("duration_sec") or s.get("duration_sec") or 0)
        if dur and not (15 <= dur <= 180):
            skipped.append(f"{tag}: duração {dur:.0f}s fora do limite de Shorts")
            continue
        tt = s.get("tiktok", {})
        tags = " ".join("#" + h.lstrip("#") for h in tt.get("hashtags", []))
        out.append({"date": day, "slot": slot, "video": path, "duration": dur,
                    "yt_title": s["youtube"]["title"], "yt_description": s["youtube"]["description"],
                    "yt_tags": s["youtube"].get("tags", []),
                    "tt_caption": (tt.get("caption", "") + ("\n\n" + tags if tags else "")).strip(),
                    "tt_cover": tt.get("cover_text", "")})
    return out, skipped


# ---------------------------------------------------------------- plataformas (reais ou simuladas)
class Mock:
    """Plataforma falsa para testes. Visualizações seguem uma curva escondida por hora."""
    true_curve = {h: 0.5 * math.exp(-((h - 20) ** 2) / 8) + 0.3 * math.exp(-((h - 13) ** 2) / 4) for h in range(24)}

    def __init__(self, seed=1):
        self.rng = random.Random(seed)

    def upload(self, *a, **k):
        return {"id": "mock-" + hashlib.md5(str(self.rng.random()).encode()).hexdigest()[:10]}

    def views(self, hour: int, age_h: float, quality: float) -> int:
        base = math.exp(5 + quality + self.true_curve[hour] + self.rng.gauss(0, 0.6))
        return int(base * min(1.0, age_h / 24) ** 0.7)


def ready(platform: str) -> bool:
    return C.youtube_ready() if platform == "youtube" else (C.tiktok_ready() or C.zernio_ready())


def key(day: str, slot: int, platform: str) -> str:
    return f"{day}/slot-{slot}/{platform}"


# ---------------------------------------------------------------- run
def cmd_run(day: str, report: list[str], now: bool = False, slots: set[int] | None = None) -> None:
    posts = load_posts()
    collect_metrics(posts, report)
    items, skipped = candidates(day)
    if slots:
        items = [it for it in items if it["slot"] in slots]
    for s in skipped:
        report.append("pulou " + s)
    posted_hashes = {(p["platform"], p.get("sha256")) for p in posts if p.get("state") not in ("failed", "skipped")}
    by_key = {p["key"]: p for p in posts}
    for platform in PLATFORMS:
        if not ready(platform):
            if platform == "tiktok" and not now:
                cmd_kit(day, report, items)
                continue
            report.append(f"{platform}: sem autorização ainda — nada postado nessa plataforma "
                          + ("(ver README, 'Autorizar o YouTube')" if platform == "youtube" else "(conta TikTok pendente)"))
            continue
        todo = []
        kit_path = KIT_DIR / day / "kit.json"
        kit_slots = set(json.loads(kit_path.read_text())) if platform == "tiktok" and kit_path.exists() else set()
        for it in items:
            if str(it["slot"]) in kit_slots:   # já virou kit manual: o the owner posta, não duplicar
                continue
            k = key(day, it["slot"], platform)
            if k in by_key and by_key[k].get("state") not in ("failed", "pulled"):
                continue
            h = sha256(it["video"])
            if (platform, h) in posted_hashes:
                report.append(f"{platform} slot {it['slot']}: esse arquivo já foi postado antes, pulou")
                continue
            it["sha256"] = h
            todo.append(it)
        if not todo:
            continue
        day_local = date.fromisoformat(day)
        taken = [_dt(p["publish_at_utc"]).astimezone(ZoneInfo(C.AUDIENCE_TZ)) for p in posts
                 if p["platform"] == platform and p.get("state") in ("scheduled", "queued", "published")
                 and abs((_dt(p["publish_at_utc"]) - now_utc()).total_seconds()) < 3 * 86400]
        if now:   # postagem manual imediata (pedido do the owner); fica marcada como manual
            times = []
            for i in range(len(todo)):
                t = now_utc() + timedelta(minutes=3 + 60 * i)
                loc = t.astimezone(ZoneInfo(C.AUDIENCE_TZ))
                times.append({"publish_at_utc": t, "local": loc.isoformat(), "hour": loc.hour,
                              "sample": None, "mean": None, "sd": None, "n_eff": None, "manual": True})
        else:
            times = scheduler.choose_times(posts, platform, day_local, len(todo), now_utc(), taken=taken)
        if len(times) < len(todo):   # rodou tarde: o resto vai para o dia seguinte
            taken += [_dt(t["local"]) for t in times]
            times += scheduler.choose_times(posts, platform, day_local + timedelta(days=1),
                                            len(todo) - len(times), now_utc(), taken=taken)
        for it, t in zip(todo, times):
            rec = {"key": key(day, it["slot"], platform), "date": day, "slot": it["slot"], "platform": platform,
                   "title": it["yt_title"], "video": str(it["video"]), "sha256": it["sha256"],
                   "publish_at_utc": _iso(t["publish_at_utc"]), "local_time": t["local"],
                   "local_hour": t["hour"], "weekday": _dt(t["local"]).weekday(),
                   "choice": {k2: t.get(k2) for k2 in ("sample", "mean", "sd", "n_eff", "manual")},
                   "snapshots": [], "mock": C.MOCK, "created_at": _iso(now_utc())}
            if platform == "youtube":
                try:
                    if C.MOCK:
                        res = Mock(seed=None).upload()
                    else:
                        from platforms import youtube as yt
                        res = yt.upload(it["video"], it["yt_title"], it["yt_description"], it["yt_tags"],
                                        t["publish_at_utc"])
                    rec.update(state="scheduled", platform_id=res["id"], studio_pending=True)
                    report.append(f"youtube slot {it['slot']}: agendado para {t['local'][11:16]} (Nova York) "
                                  f"https://youtube.com/shorts/{res['id']}")
                except Exception as e:  # noqa: BLE001
                    rec.update(state="failed", error=str(e)[:500])
                    report.append(f"youtube slot {it['slot']}: falhou — {str(e)[:200]}")
            elif C.zernio_ready() and not C.MOCK:   # TikTok agendado pelo Zernio (publica sozinho na hora)
                try:
                    from platforms import zernio as zn
                    import tiktok_variante   # versão TikTok: ritmo 1,08x, gancho escrito nos 3,5 s iniciais, barra de progresso
                    tt_video = tiktok_variante.preparar(Path(it["video"]), it.get("yt_title", ""))
                    res = zn.schedule(tt_video, it["tt_caption"], t["publish_at_utc"])
                    rec.update(state="scheduled", platform_id=None, zernio_id=res["id"], via="zernio",
                               caption=it["tt_caption"])
                    report.append(f"tiktok slot {it['slot']}: agendado via Zernio para {t['local'][11:16]} (Nova York)")
                except Exception as e:  # noqa: BLE001
                    rec.update(state="failed", via="zernio", error=str(e)[:500])
                    report.append(f"tiktok slot {it['slot']}: Zernio falhou — {str(e)[:200]}")
            else:
                rec.update(state="queued", caption=it["tt_caption"])
                report.append(f"tiktok slot {it['slot']}: na fila para {t['local'][11:16]} (Nova York)")
            posts = [p for p in posts if p["key"] != rec["key"]] + [rec]
            save_posts(posts)
    import reenvio_canal   # guarda os vídeos postados para poder repostar quem ficar em 0 views
    reenvio_canal.guardar_videos(posts, report)
    tick(posts, report, measure=False)


# ---------------------------------------------------------------- kit manual do TikTok
KIT_DIR = Path(__file__).resolve().parent / "tiktok-manual"
BRT = ZoneInfo("America/Sao_Paulo")


def cmd_kit(day: str, report: list[str], items: list[dict] | None = None) -> None:
    """Enquanto o app do TikTok não é aprovado, o the owner posta à mão: um kit por vídeo aprovado
    em tiktok-manual/<dia>/slot-N/ (AAAA-MM-DD-ordem-HHMM-assunto.mp4, legenda.txt, capa.txt) + LEIA.md com horários."""
    import shutil
    if items is None:
        items, _ = candidates(day)
    if not items:
        report.append(f"kit TikTok {day}: nenhum vídeo aprovado ainda")
        return
    out = KIT_DIR / day
    out.mkdir(parents=True, exist_ok=True)
    idx_path = out / "kit.json"
    idx = json.loads(idx_path.read_text()) if idx_path.exists() else {}
    posts = load_posts()
    taken = [_dt(v["horario_utc"]).astimezone(ZoneInfo(C.AUDIENCE_TZ)) for v in idx.values()]
    for it in items:   # vídeo refeito e reaprovado depois do kit: troca o arquivo se ainda não foi postado
        v = idx.get(str(it["slot"]))
        if v and not v.get("postado_utc") and v.get("arquivo"):
            f = out / f"slot-{it['slot']}" / v["arquivo"]
            if f.exists() and sha256(f) != sha256(Path(it["video"])):
                shutil.copyfile(it["video"], f)
                (f.parent / "legenda.txt").write_text(it["tt_caption"] + "\n")
                (f.parent / "capa.txt").write_text((it.get("tt_cover") or "") + "\n")
                report.append(f"kit TikTok slot {it['slot']}: trocado pela versão nova aprovada")
    new = [it for it in items if str(it["slot"]) not in idx]
    times = scheduler.choose_times(posts, "tiktok", date.fromisoformat(day), len(new), now_utc(), taken=taken)
    if len(times) < len(new):
        times += scheduler.choose_times(posts, "tiktok", date.fromisoformat(day) + timedelta(days=1),
                                        len(new) - len(times), now_utc(), taken=taken + [_dt(t["local"]) for t in times])
    for it, t in zip(new, times):
        d = out / f"slot-{it['slot']}"
        d.mkdir(exist_ok=True)
        shutil.copyfile(it["video"], d / "video.mp4")   # renomeado logo abaixo
        (d / "legenda.txt").write_text(it["tt_caption"] + "\n")
        (d / "capa.txt").write_text((it.get("tt_cover") or "") + "\n")
        idx[str(it["slot"])] = {"titulo": it["yt_title"], "horario_utc": _iso(t["publish_at_utc"])}
    _name_kit_videos(out, idx)
    idx_path.write_text(json.dumps(idx, indent=1, ensure_ascii=False))
    lines = [f"# TikTok: postar à mão ({day})", "",
             "Até o TikTok aprovar o app, poste estes vídeos pelo celular, na ordem. Em cada pasta: o vídeo "
             "(nome = data-ordem-hora-assunto.mp4), "
             "`legenda.txt` (copiar e colar, já com hashtags) e `capa.txt` (texto da capa). "
             "Ao postar, ligue \"Conteúdo gerado por IA\". Mais rápido: no computador, em tiktok.com/tiktokstudio/upload, "
             "envie vários de uma vez com \"Agendar\" no horário indicado (até 10 dias à frente).", ""]
    for slot in sorted(idx, key=lambda k: idx[k]["horario_utc"]):
        v = idx[slot]
        if v.get("postado_utc"):
            h = _dt(v["postado_utc"]).astimezone(BRT)
            lines.append(f"- ✅ postado {h:%d/%m %H:%M} (Brasília): slot {slot}, {v['titulo']} → `slot-{slot}/`")
            continue
        h = _dt(v["horario_utc"]).astimezone(BRT)
        lines.append(f"- **{h:%d/%m %H:%M} (Brasília)**: {v['titulo']} → `slot-{slot}/{v.get('arquivo', '')}`")
    (out / "LEIA.md").write_text("\n".join(lines) + "\n")
    for slot in sorted(idx, key=lambda k: idx[k]["horario_utc"]):
        if idx[slot].get("postado_utc"):
            continue
        h = _dt(idx[slot]["horario_utc"]).astimezone(BRT)
        report.append(f"kit TikTok slot {slot}: postar à mão {h:%d/%m %H:%M} (Brasília) — "
                      f"{out / ('slot-' + slot) / idx[slot].get('arquivo', '')}")


_STOP = {"a", "an", "the", "and", "of", "to", "in", "on", "for", "is", "it", "his", "her", "your", "why", "how", "that"}


def _name_kit_videos(out: Path, idx: dict) -> None:
    """Dá a cada vídeo do kit um nome que o the owner reconhece no celular: AAAA-MM-DD-ordem-HHMM-assunto.mp4
    (data e hora de Brasília, ordem de postagem do dia)."""
    for n, slot in enumerate(sorted(idx, key=lambda k: idx[k]["horario_utc"]), 1):
        v = idx[slot]
        h = _dt(v["horario_utc"]).astimezone(BRT)
        words = [w for w in re.sub(r"[^a-z0-9 ]+", " ", re.sub(r"['’]", "", v["titulo"].lower())).split() if w not in _STOP][:4]
        name = f"{out.name}-{n}-{h:%H%M}-{'-'.join(words) or 'video'}.mp4"
        d = out / f"slot-{slot}"
        mp4s = sorted(d.glob("*.mp4")) if d.exists() else []
        if not mp4s:
            continue
        if mp4s[0].name != name:
            mp4s[0].rename(d / name)
        for extra in mp4s[1:]:
            extra.unlink()
        v["arquivo"] = name


# ---------------------------------------------------------------- tick: TikTok na hora + métricas
def tick(posts: list[dict] | None = None, report: list[str] | None = None, measure: bool = True) -> None:
    posts = posts if posts is not None else load_posts()
    report = report if report is not None else []
    if C.tiktok_ready():
        for p in posts:
            if p["platform"] != "tiktok" or p.get("state") != "queued":
                continue
            due = _dt(p["publish_at_utc"])
            if due > now_utc():
                continue
            late_h = (now_utc() - due).total_seconds() / 3600
            if late_h > 6:
                # muito atrasado: re-sorteia o horário para não contaminar o teste
                p["state"] = "failed"
                p["error"] = f"tick chegou {late_h:.1f} h atrasado; volta para a fila no próximo run"
                continue
            try:
                if C.MOCK:
                    res = {"publish_id": "mock", "privacy": "PUBLIC_TO_EVERYONE"}
                else:
                    from platforms import tiktok as tt
                    res = tt.publish(Path(p["video"]), p["caption"])
                    if tt.new_refresh_token() and tt.new_refresh_token() != C.TT_REFRESH_TOKEN:
                        set_env({"TIKTOK_REFRESH_TOKEN": tt.new_refresh_token()})
                actual = now_utc()
                local = actual.astimezone(ZoneInfo(C.AUDIENCE_TZ))
                p.update(state="publishing", publish_id=res["publish_id"], privacy=res["privacy"],
                         publish_at_utc=_iso(actual), local_hour=local.hour, local_time=local.isoformat())
                if res["privacy"] != "PUBLIC_TO_EVERYONE":
                    p["note"] = f"postado como {res['privacy']}: app do TikTok ainda não auditado"
                report.append(f"tiktok slot {p['slot']} ({p['date']}): postado {local:%H:%M} (Nova York)"
                              + (f" — {p['note']}" if p.get("note") else ""))
            except Exception as e:  # noqa: BLE001
                p.update(state="failed", error=str(e)[:500])
                report.append(f"tiktok slot {p['slot']}: falhou — {str(e)[:200]}")
        save_posts(posts)
    if measure:
        collect_metrics(posts, report)
        import reenvio_canal   # regra do dono: 0 views depois de horas no ar -> repostar com textos novos
        if reenvio_canal.rodar(posts, report):
            save_posts(posts)


def collect_metrics(posts: list[dict], report: list[str]) -> None:
    now = now_utc()
    changed = False
    for platform in PLATFORMS:
        if not ready(platform) or C.MOCK:
            continue
        try:
            if platform == "youtube":
                from platforms import youtube as yt
                live = [p for p in posts if p["platform"] == "youtube" and p.get("platform_id")
                        and p.get("state") in ("scheduled", "published", "pull_pending")
                        and (now - _dt(p["publish_at_utc"])) < timedelta(days=7)]
                st = yt.stats([p["platform_id"] for p in live]) if live else {}
                for p in live:
                    s = st.get(p["platform_id"])
                    age = (now - _dt(p["publish_at_utc"])).total_seconds() / 3600
                    if not s:
                        if age > 1:
                            p.update(state="failed", error="vídeo sumiu do canal")
                        continue
                    if s["upload_status"] in ("rejected", "failed", "deleted"):
                        p.update(state="failed", error=f"YouTube: {s['upload_status']} {s.get('rejection') or ''}")
                        continue
                    if p["state"] == "pull_pending" and s["privacy"] == "public":
                        p.update(state="published", studio_pull_pending=False,
                                 note="Revisor Geral pediu para tirar, mas foi ao ar antes do Studio")
                    elif p["state"] == "pull_pending" and s["privacy"] == "private" and age > 0:
                        p.update(state="pulled", studio_pull_pending=False)   # o Studio já tirou
                    if p["state"] == "scheduled" and age > 0:
                        if s["privacy"] == "public":
                            p["state"] = "published"
                        elif age > 2:
                            p["note"] = ("continua privado depois do horário: projeto da API ainda sem auditoria "
                                         "do YouTube (README, passo 5)")
                    if p["state"] == "published" and age > 0:
                        p["snapshots"].append({"t": _iso(now), "age_h": round(age, 2), **{k: s[k] for k in ("views", "likes", "comments")}})
                        changed = True
                old = [p for p in posts if p["platform"] == "youtube" and p.get("state") == "published"
                       and timedelta(days=3) <= now - _dt(p["publish_at_utc"]) <= timedelta(days=14)]
                if old:
                    start = min(_dt(p["publish_at_utc"]) for p in old).date().isoformat()
                    ret = yt.retention([p["platform_id"] for p in old], start, now.date().isoformat())
                    for p in old:
                        if p["platform_id"] in ret:
                            p["retention"] = ret[p["platform_id"]]
                            changed = True
            else:
                if C.zernio_ready():
                    from platforms import zernio as zn
                    for p in posts:
                        if p["platform"] == "tiktok" and p.get("via") == "zernio" and p.get("state") == "scheduled" \
                                and p.get("zernio_id") and _dt(p["publish_at_utc"]) < now:
                            s = zn.post_status(p["zernio_id"])
                            if s["status"] == "published" or s["platform_status"] == "published":
                                p.update(state="published", url=s.get("url"))
                                changed = True
                            elif s["status"] == "failed" or s["platform_status"] == "failed":
                                p.update(state="failed", error=f"Zernio: {s.get('error')}")
                                changed = True
                    changed |= zernio_metrics(posts, now)
                if not C.tiktok_ready():
                    continue
                from platforms import tiktok as tt
                for p in posts:
                    if p["platform"] == "tiktok" and p.get("state") == "publishing":
                        s = tt.publish_status(p["publish_id"])
                        if s.get("status") == "PUBLISH_COMPLETE":
                            ids = s.get("publicaly_available_post_id") or s.get("publicly_available_post_id") or []
                            p.update(state="published", platform_id=str(ids[0]) if ids else None)
                        elif s.get("status") == "FAILED":
                            p.update(state="failed", error=str(s.get("fail_reason")))
                        changed = True
                live = [p for p in posts if p["platform"] == "tiktok" and p.get("state") == "published"
                        and p.get("platform_id") and (now - _dt(p["publish_at_utc"])) < timedelta(days=7)]
                st = tt.stats([p["platform_id"] for p in live]) if live else {}
                for p in live:
                    if p["platform_id"] in st:
                        age = (now - _dt(p["publish_at_utc"])).total_seconds() / 3600
                        p["snapshots"].append({"t": _iso(now), "age_h": round(age, 2), **st[p["platform_id"]]})
                        changed = True
        except Exception as e:  # noqa: BLE001
            report.append(f"{platform}: medição falhou — {str(e)[:200]}")
    if changed:
        for platform in PLATFORMS:
            scheduler.compute_rewards(posts, platform)
        save_posts(posts)


def zernio_metrics(posts: list[dict], now: datetime) -> bool:
    """Views/curtidas/retenção do TikTok via Zernio. Posts feitos à mão pelo the owner (kits) são achados pela legenda."""
    from platforms import zernio as zn
    an = zn.analytics()
    by_id = {p.get("zernio_id"): p for p in posts if p.get("zernio_id")}
    changed = False
    for a in an:
        if a.get("status") != "published" or not a.get("publishedAt"):
            continue
        rec = by_id.get(a["_id"])
        if rec is None:   # post manual: casa pela legenda do kit
            head = (a.get("content") or "").strip()[:60]
            for kp in sorted(KIT_DIR.glob("*/slot-*/legenda.txt")):
                if head and kp.read_text().strip()[:60] == head:
                    day, slot = kp.parent.parent.name, int(kp.parent.name.split("-")[1])
                    k = key(day, slot, "tiktok")
                    rec = next((p for p in posts if p["key"] == k), None)
                    if rec is None:
                        rec = {"key": k, "date": day, "slot": slot, "platform": "tiktok", "title": head,
                               "choice": {"manual": True}, "snapshots": [], "mock": False, "created_at": _iso(now)}
                        posts.append(rec)
                    break
            pub = _dt(a["publishedAt"].replace("Z", "+00:00"))
            if rec is None:   # legenda editada à mão: casa pelo horário registrado
                rec = next((p for p in posts if p["platform"] == "tiktok" and not p.get("zernio_id")
                            and p.get("publish_at_utc")
                            and abs((_dt(p["publish_at_utc"]) - pub).total_seconds()) < 900), None)
            if rec is None:
                continue
            loc = pub.astimezone(ZoneInfo(C.AUDIENCE_TZ))
            rec.update(zernio_id=a["_id"], manual=True, state="published", publish_at_utc=_iso(pub),
                       local_time=loc.isoformat(), local_hour=loc.hour, weekday=loc.weekday())
            rec.pop("error", None)
            by_id[a["_id"]] = rec
        if rec.get("state") == "scheduled":
            rec["state"] = "published"
        m = a.get("analytics") or {}
        age = (now - _dt(rec["publish_at_utc"])).total_seconds() / 3600
        if age <= 0 or age > 24 * 14:
            continue
        snap = {"t": _iso(now), "age_h": round(age, 2), "views": m.get("views", 0), "likes": m.get("likes", 0),
                "comments": m.get("comments", 0), "shares": m.get("shares", 0),
                "avg_watch_s": round((m.get("igReelsAvgWatchTime") or 0) / 1000, 2),
                "completion_rate": m.get("completionRate")}
        rec.setdefault("snapshots", []).append(snap)
        rec["url"] = a.get("platformPostUrl") or rec.get("url")
        changed = True
    return changed


# ---------------------------------------------------------------- status
def cmd_status(day: str | None) -> None:
    posts = load_posts()
    if day:
        posts_d = [p for p in posts if p["date"] == day]
        items, skipped = candidates(day)
        print(f"# {day}: {len(items)} vídeos postáveis")
        for s in skipped:
            print("  pulou", s)
        for p in sorted(posts_d, key=lambda p: (p["platform"], p["slot"])):
            print(f"  {p['platform']:7} slot {p['slot']} {p['state']:10} {p['local_time'][:16]} NY "
                  f"{p.get('platform_id') or ''} {p.get('error') or p.get('note') or ''}")
    for platform in PLATFORMS:
        print(f"\n## {platform} — {'ligado' if ready(platform) else 'sem autorização'}")
        mine = [p for p in posts if p["platform"] == platform]
        meas = [p for p in mine if p.get("reward") is not None]
        print(f"posts: {len(mine)}, medidos: {len(meas)}")
        print("melhores horários até agora (Nova York):")
        for ln in scheduler.summary(posts, platform)[:8]:
            print("  " + ln)


# ---------------------------------------------------------------- autorização
def _code(s: str) -> str:
    s = s.strip()
    if s.startswith("http"):
        q = parse_qs(urlparse(s).query)
        if "code" not in q:
            sys.exit("o endereço colado não tem '?code=' — copie o endereço inteiro da barra do navegador")
        return q["code"][0]
    return s


def cmd_auth(what: str, arg: str | None, client_json: str | None) -> None:
    if what == "zernio-key":   # chave da API do Zernio (TikTok); testa e acha a conta TikTok conectada
        C.ZERNIO_API_KEY = arg or sys.exit("faltou a chave")
        from platforms import zernio as zn
        tts = [a for a in zn.accounts() if a.get("platform") == "tiktok"]
        if not tts:
            sys.exit("chave ok, mas nenhuma conta TikTok conectada no Zernio")
        set_env({"ZERNIO_API_KEY": arg, "ZERNIO_TIKTOK_ACCOUNT_ID": tts[0]["_id"]})
        print("Zernio ok, TikTok:", tts[0].get("username") or tts[0].get("displayName") or tts[0]["_id"])
        print(json.dumps(zn.creator_info(tts[0]["_id"]), ensure_ascii=False)[:800])
        return
    if what == "youtube-url":
        if client_json:
            j = json.loads(Path(client_json).read_text())
            j = j.get("installed") or j.get("web") or j
            set_env({"YOUTUBE_CLIENT_ID": j["client_id"], "YOUTUBE_CLIENT_SECRET": j["client_secret"]})
            C.YT_CLIENT_ID = j["client_id"]
        from platforms import youtube as yt
        print(yt.auth_url(C.YT_CLIENT_ID or sys.exit("faltou --client-json")))
    elif what == "youtube-code":
        from platforms import youtube as yt
        cid, sec = C.env("YOUTUBE_CLIENT_ID"), C.env("YOUTUBE_CLIENT_SECRET")
        tok = yt.exchange_code(cid, sec, _code(arg or ""))
        if "refresh_token" not in tok:
            sys.exit("o Google não devolveu refresh_token; gere o link de novo (ele já pede prompt=consent)")
        set_env({"YOUTUBE_REFRESH_TOKEN": tok["refresh_token"]})
        C.YT_REFRESH_TOKEN = tok["refresh_token"]
        ch = yt.channel()
        print(f"ok: canal '{ch['snippet']['title']}' ({ch['id']}) autorizado. Token salvo em publicador/.env")
    elif what == "tiktok-url":
        from platforms import tiktok as tt
        print(tt.auth_url())
    elif what == "tiktok-code":
        from platforms import tiktok as tt
        tok = tt.exchange_code(_code(arg or ""))
        set_env({"TIKTOK_REFRESH_TOKEN": tok["refresh_token"]})
        print(f"ok: TikTok autorizado (escopos {tok.get('scope')}). Token salvo em publicador/.env")
    else:
        sys.exit(f"auth desconhecido: {what}")


# ---------------------------------------------------------------- simulação
def cmd_simulate(days: int, seed: int) -> None:
    """Roda o aprendizado com uma curva escondida (pico 20h, segundo pico 13h) e mostra se ele encontra."""
    rng = random.Random(seed)
    mock = Mock(seed)
    posts: list[dict] = []
    start = datetime(2027, 1, 4, 5, 0, tzinfo=ZoneInfo(C.AUDIENCE_TZ))
    best = sum(sorted((mock.true_curve[h] for h in C.CANDIDATE_HOURS), reverse=True)[:5]) / 5
    for d in range(days):
        day_start = start + timedelta(days=d)
        now = day_start.astimezone(UTC)
        # mede os posts de ontem (~24h)
        for p in posts:
            if not p["snapshots"]:
                age = (now + timedelta(hours=10) - _dt(p["publish_at_utc"])).total_seconds() / 3600
                if age >= 16:
                    p["snapshots"].append({"age_h": age, "views": mock.views(p["local_hour"], age, p["q"])})
                    p["state"] = "published"
        times = scheduler.choose_times(posts, "youtube", day_start.date(), 5, now, rng)
        for i, t in enumerate(times):
            posts.append({"key": f"{d}-{i}", "platform": "youtube", "state": "scheduled",
                          "publish_at_utc": _iso(t["publish_at_utc"]), "local_hour": t["hour"],
                          "weekday": day_start.weekday(), "snapshots": [], "q": rng.gauss(0, 0.5)})
        if d in (6, 13, 29, days - 1):
            last = posts[-35:]
            got = sum(mock.true_curve[p["local_hour"]] for p in last) / len(last)
            rand = sum(mock.true_curve[h] for h in C.CANDIDATE_HOURS) / len(C.CANDIDATE_HOURS)
            print(f"dia {d + 1:3}: ganho médio da semana {got:.2f} (horário aleatório {rand:.2f}, "
                  f"melhor possível {best:.2f})")
    print("\nranking aprendido:")
    for ln in scheduler.summary(posts, "youtube")[:6]:
        print("  " + ln)


# ---------------------------------------------------------------- tirar do ar (Revisor Geral)
def cmd_pull(day: str, slot: int, reason: str, report: list[str]) -> None:
    """Vídeo agendado reprovado pelo Revisor Geral: sai do ar antes da hora. Pela API se o token permitir;
    senão fica `pull_pending` e o passo vai para o YouTube Studio (`studio-pending`). A vaga só é reaberta para
    o vídeo refeito quando o antigo já está privado (state=pulled). Publicado nunca é apagado."""
    posts = load_posts()
    p = next((x for x in posts if x.get("key") == key(day, slot, "youtube")), None)
    if not p:
        report.append(f"youtube slot {slot} ({day}): nada agendado; a revisão só bloqueia o upload")
    elif p.get("state") == "published":
        report.append(f"youtube slot {slot} ({day}): já publicado, fica no ar")
    elif p.get("state") == "scheduled":
        p["pull_reason"] = reason
        try:
            if not C.MOCK:
                from platforms import youtube as yt
                yt.unschedule(p["platform_id"])
            p.update(state="pulled", pulled_at=_iso(now_utc()), studio_pull_pending=False)
            report.append(f"youtube slot {slot} ({day}): tirado do agendamento (privado) — vaga aberta para o vídeo refeito")
        except Exception as e:  # noqa: BLE001
            if "já está público" in str(e):
                p.update(state="published")
                save_posts(posts)
                report.append(f"youtube slot {slot} ({day}): já tinha ido ao ar, fica (nunca apagar o publicado)")
                return
            p.update(state="pull_pending", studio_pull_pending=True, pull_error=str(e)[:300])
            report.append(f"youtube slot {slot} ({day}): API não deixou tirar ({str(e)[:120]}); "
                          f"fica para o Studio: https://studio.youtube.com/video/{p['platform_id']}/edit "
                          "-> Visibilidade: Privado, depois `publisher.py pulled-done <id>`")
        save_posts(posts)
    tt = next((x for x in posts if x.get("key") == key(day, slot, "tiktok") and x.get("state") == "queued"), None)
    if tt:
        tt.update(state="pulled", pulled_at=_iso(now_utc()), pull_reason=reason)
        save_posts(posts)
        report.append(f"tiktok slot {slot} ({day}): tirado da fila")
    tz = next((x for x in posts if x.get("key") == key(day, slot, "tiktok") and x.get("state") == "scheduled"
               and x.get("zernio_id")), None)
    if tz:
        try:
            if not C.MOCK:
                from platforms import zernio as zn
                zn.cancel(tz["zernio_id"])
            tz.update(state="pulled", pulled_at=_iso(now_utc()), pull_reason=reason)
            report.append(f"tiktok slot {slot} ({day}): agendamento no Zernio cancelado — vaga aberta para o vídeo refeito")
        except Exception as e:  # noqa: BLE001
            tz["pull_error"] = str(e)[:300]
            report.append(f"tiktok slot {slot} ({day}): Zernio não deixou cancelar ({str(e)[:160]})")
        save_posts(posts)
    kit = KIT_DIR / day / "kit.json"
    if kit.exists():
        idx = json.loads(kit.read_text())
        v = idx.get(str(slot))
        if v and not v.get("postado_utc"):
            import shutil
            idx.pop(str(slot))
            shutil.rmtree(KIT_DIR / day / f"slot-{slot}", ignore_errors=True)
            kit.write_text(json.dumps(idx, indent=1, ensure_ascii=False))
            leia = KIT_DIR / day / "LEIA.md"
            if leia.exists():
                leia.write_text("\n".join(ln for ln in leia.read_text().splitlines() if f"slot-{slot}/" not in ln) + "\n")
            report.append(f"kit TikTok slot {slot} ({day}): retirado (não postar); o refeito ganha kit novo")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("--date", default=now_utc().date().isoformat())
    r.add_argument("--now", action="store_true", help="posta já (manual), sem sortear horário")
    r.add_argument("--slot", type=int, action="append", help="só esses slots")
    sub.add_parser("tick")
    sub.add_parser("reenvio")
    sub.add_parser("studio-pending")
    sd = sub.add_parser("studio-done"); sd.add_argument("ids", nargs="+")
    pl = sub.add_parser("pull"); pl.add_argument("--date", required=True); pl.add_argument("--slot", type=int, required=True)
    pl.add_argument("--reason", default="")
    pd = sub.add_parser("pulled-done"); pd.add_argument("ids", nargs="+")
    k = sub.add_parser("kit"); k.add_argument("--date", default=now_utc().date().isoformat())
    sub.add_parser("metrics")
    s = sub.add_parser("status"); s.add_argument("--date")
    a = sub.add_parser("auth"); a.add_argument("what"); a.add_argument("arg", nargs="?"); a.add_argument("--client-json")
    m = sub.add_parser("simulate"); m.add_argument("--days", type=int, default=60); m.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    report: list[str] = []
    if args.cmd == "run":
        cmd_run(args.date, report, now=args.now, slots=set(args.slot or []))
    elif args.cmd == "studio-pending":
        ids = [p["platform_id"] for p in load_posts() if p["platform"] == "youtube" and p.get("studio_pending")
               and p.get("state") in ("scheduled", "published")]
        pulls = [p["platform_id"] for p in load_posts() if p.get("studio_pull_pending")]
        print("\n".join(f"https://studio.youtube.com/video/{i}/edit" for i in ids) or "nada pendente")
        for i in pulls:
            print(f"TIRAR DO AR (Revisor Geral): https://studio.youtube.com/video/{i}/edit -> Visibilidade: Privado "
                  f"(sem agendar), Salvar; depois python publisher.py pulled-done {i}")
        return
    elif args.cmd == "pull":
        cmd_pull(args.date, args.slot, args.reason, report)
    elif args.cmd == "pulled-done":
        posts = load_posts()
        for p in posts:
            if p.get("platform_id") in args.ids and p.get("state") == "pull_pending":
                p.update(state="pulled", pulled_at=_iso(now_utc()), studio_pull_pending=False)
        save_posts(posts)
        return
    elif args.cmd == "studio-done":
        posts = load_posts()
        for p in posts:
            if p.get("platform_id") in args.ids:
                p["studio_pending"] = False
        save_posts(posts)
        return
    elif args.cmd == "kit":
        cmd_kit(args.date, report)
    elif args.cmd == "reenvio":
        import reenvio_canal
        posts = load_posts()
        if reenvio_canal.rodar(posts, report):
            save_posts(posts)
    elif args.cmd == "tick":
        tick(report=report)
    elif args.cmd == "metrics":
        posts = load_posts(); collect_metrics(posts, report)
    elif args.cmd == "status":
        return cmd_status(args.date)
    elif args.cmd == "auth":
        return cmd_auth(args.what, args.arg, args.client_json)
    elif args.cmd == "simulate":
        return cmd_simulate(args.days, args.seed)
    print("\n".join(report) or "nada a fazer")


if __name__ == "__main__":
    main()
