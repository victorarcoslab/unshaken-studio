#!/usr/bin/env python3
"""Revisor Geral do canal estoico (Unshaken Tales) — a última palavra antes de um vídeo ir ao ar.

Revisa TODOS os vídeos do canal, dos dois criadores, depois que o QA 1 ou o QA 2 aprovou. O QA olha um vídeo
por vez; o Revisor olha o CANAL: o vídeo no meio dos outros do mesmo dia e dos dias vizinhos (títulos, ganchos,
estilos, músicas e capas parecidos demais), como um espectador que rola o perfil, e com olhos novos (gancho nos
3 primeiros segundos, a lição chega, final, números plausíveis, título e capa honestos).

  python revisor.py queue                       fila: aprovados pelo QA ainda sem revisão final (mais urgente primeiro)
  python revisor.py next                        imprime "D N" do mais urgente, ou nada
  python revisor.py check   --date D --slot N   checagens do canal + faixa do dia (imagem) e reserva o vídeo
  python revisor.py review  --date D --slot N   tudo que a sessão precisa olhar e julgar
  python revisor.py verdict --date D --slot N --visual pass|fail --seo pass|fail --value pass|fail [--bad-shots 3,7] --notes "..."
  python revisor.py status  [--date D]          tabela (o Publicador lê data/reviews/<D>.json)
  python revisor.py release --date D --slot N   solta uma reserva travada

Reprovação: volta para o QA como `final_review` do item (qualidade/data/qa/<D>.json) -> o item fica
needs_review e o `qa.py fix` do QA 1 manda refazer (mesmo limite de refações). Se o vídeo já estava agendado
no YouTube, o Revisor manda o Publicador tirá-lo do ar antes da hora (`publisher.py pull`).
Aprovação vale só para o MESMO arquivo (sha256): se o MP4 mudar, precisa revisar de novo.
Nunca pergunta nada ao the owner. Grátis e offline (ffmpeg + PIL + numpy).
"""
from __future__ import annotations
import argparse
import contextlib
import json
import os
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
AGENTES = HERE.parent
QUAL = AGENTES / "qualidade"
sys.path.insert(0, str(QUAL))
import config as QCFG  # noqa: E402  (config do QA: caminhos)
import checks  # noqa: E402
import media  # noqa: E402
import originality as O  # noqa: E402

DATA = HERE / "data"
REVIEWS = Path(os.environ.get("REVISOR_OUT_DIR", DATA / "reviews"))
CLAIMS = DATA / "claims"
FEEDBACK = QCFG.FEEDBACK_DIR
WORKER = os.environ.get("REVISOR_WORKER", "revisor-geral")
STALE_MIN = 30
BUFFER_DAYS = 7            # fila/status cobrem hoje..hoje+7 (buffer de 7 dias, 2026-11-29)
WINDOW_DAYS = 3            # compara com os vídeos de D-3 .. D+3
DEADLINE_DAYS = 0          # o Publicador só sobe sem revisão final o vídeo de hoje
POSTS = AGENTES / "publicador" / "data" / "posts.json"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load(p: Path):
    try:
        return json.loads(Path(p).read_text())
    except Exception:  # noqa: BLE001
        return None


# ------------------------------------------------------------------ reservas (pipeline diário x tarefa de 2 h)
def _claim(day: str, slot: int) -> Path:
    return CLAIMS / day / f"slot-{slot}.json"


def acquire(day: str, slot: int) -> bool:
    p = _claim(day, slot)
    p.parent.mkdir(parents=True, exist_ok=True)
    cur = load(p)
    fresh = p.exists() and time.time() - p.stat().st_mtime < STALE_MIN * 60
    if cur and fresh:
        if cur.get("pid_tag") == _tag():
            p.touch()
            return True
        return False
    with contextlib.suppress(FileNotFoundError):
        p.unlink()
    try:
        fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w") as f:
        json.dump({"worker": WORKER, "pid_tag": _tag(), "since": now()}, f)
    time.sleep(1.0)
    return (load(p) or {}).get("pid_tag") == _tag()


def _tag() -> str:
    # mesma sessão = mesmo REVISOR_SESSION (a tarefa exporta um); sem ele, o host
    return os.environ.get("REVISOR_SESSION") or os.uname().nodename


def release(day: str, slot: int, force: bool = False) -> None:
    p = _claim(day, slot)
    cur = load(p) or {}
    if force or not cur or cur.get("pid_tag") == _tag():
        with contextlib.suppress(FileNotFoundError):
            p.unlink()


@contextlib.contextmanager
def locked(name: str, timeout: float = 60):
    p = CLAIMS / "_locks" / f"{name}.lock"
    p.parent.mkdir(parents=True, exist_ok=True)
    t0, got = time.time(), False
    while time.time() - t0 < timeout:
        try:
            os.close(os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
            got = True
            break
        except FileExistsError:
            with contextlib.suppress(FileNotFoundError):
                if time.time() - p.stat().st_mtime > 300:
                    p.unlink()
                    continue
            time.sleep(0.5)
    try:
        yield
    finally:
        if got:
            with contextlib.suppress(FileNotFoundError):
                p.unlink()


# ------------------------------------------------------------------ arquivos
def rev_path(day: str) -> Path:
    return REVIEWS / f"{day}.json"


def load_reviews(day: str) -> dict:
    return load(rev_path(day)) or {"schema_version": "1.0", "agent": "revisor-geral", "date": day, "items": []}


def save_item(day: str, item: dict) -> None:
    REVIEWS.mkdir(parents=True, exist_ok=True)
    with locked(f"reviews-{day}"):
        r = load_reviews(day)
        r["items"] = sorted([i for i in r["items"] if i["slot"] != item["slot"]] + [item], key=lambda i: i["slot"])
        r["generated_at"] = now()
        tmp = rev_path(day).with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(r, indent=1, ensure_ascii=False))
        tmp.replace(rev_path(day))


def rev_item(day: str, slot: int) -> dict:
    return next((i for i in load_reviews(day)["items"] if i["slot"] == slot), None) or {"slot": slot}


def qa_item(day: str, slot: int) -> dict:
    s = load(QCFG.QA_DIR / f"{day}.json") or {}
    return next((i for i in s.get("items", []) if int(i.get("slot", 0)) == slot), {}) or {}


def mp4(day: str, slot: int) -> Path:
    return QCFG.VIDEOS_DIR / day / f"slot-{slot}.mp4"


def posts() -> list[dict]:
    return load(POSTS) or []


def yt_post(day: str, slot: int) -> dict | None:
    return next((p for p in posts() if p.get("key") == f"{day}/slot-{slot}/youtube"), None)


def final_status(day: str, slot: int) -> tuple[str, str | None]:
    """('pass'|'fail'|'pending'|'stale', notas) para o MP4 atual."""
    it = rev_item(day, slot)
    f = mp4(day, slot)
    if not it.get("result"):
        return "pending", None
    if not f.exists() or it.get("sha256") != checks.sha256(f):
        return "stale", None
    return it["result"], it.get("notes")


# ------------------------------------------------------------------ fila
def queue() -> list[tuple[str, int, str]]:
    """Aprovados pelo QA (para o MP4 atual) sem revisão final. Mais urgente primeiro: o que já está agendado e vai
    ao ar antes, depois as datas mais próximas."""
    t = datetime.now(timezone.utc).date()
    rows = []
    for i in range(0, BUFFER_DAYS + 2):
        day = (t + timedelta(days=i)).isoformat()
        s = load(QCFG.QA_DIR / f"{day}.json") or {}
        for it in s.get("items", []):
            n = int(it["slot"])
            f = mp4(day, n)
            if it.get("status") != "pass" or not f.exists() or it.get("sha256") != checks.sha256(f):
                continue
            st, _ = final_status(day, n)
            if st in ("pass", "fail"):
                continue
            c = load(_claim(day, n))
            if c and time.time() - _claim(day, n).stat().st_mtime < STALE_MIN * 60 and c.get("pid_tag") != _tag():
                continue
            p = yt_post(day, n)
            live = p and (p.get("state") == "published" or (p.get("publish_at_utc") or "9") < now())
            if live:
                when = "0"            # já no ar: revisa mesmo assim (se reprovar, vira lição), mas por último
                key = "9" + day
            else:
                when = (p or {}).get("publish_at_utc") or day + "T23:59"
                key = "0" + when
            rows.append((key, day, n, "agendado " + when[:16] if p else "ainda não subiu"))
    rows.sort()
    return [(d, n, w) for _, d, n, w in rows]


# ------------------------------------------------------------------ checagens do canal
def _video_meta(day: str) -> dict[int, dict]:
    man = load(QCFG.VIDEOS_DIR / day / "manifest.json") or {}
    return {int(v["slot"]): v for v in man.get("items", []) if v.get("slot") is not None}


def _seo(day: str) -> dict[int, dict]:
    s = load(QCFG.SEO_DIR / f"{day}.json") or {}
    return {int(v["slot"]): v for v in s.get("items", []) if v.get("slot") is not None}


def _script(day: str) -> dict[int, dict]:
    s = load(QCFG.SCRIPTS_DIR / f"{day}.json") or {}
    return {int(v["slot"]): v for v in s.get("scripts", s.get("items", [])) if v.get("slot") is not None}


_DH = DATA / "first_frames.json"


def first_hash(day: str, slot: int) -> str | None:
    """dHash do quadro de 1 s (é o que o espectador vê no feed/perfil). Guardado por sha do MP4."""
    f = mp4(day, slot)
    if not f.exists():
        return None
    cache = load(_DH) or {}
    sha = checks.sha256(f)
    if sha in cache:
        return cache[sha]
    out = DATA / "frames" / f"{day}-s{slot}-1s.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        media.frame_at(f, 1.0, out, 270)
        h = O.dhash(out)
    except Exception:  # noqa: BLE001
        return None
    cache[sha] = h
    _DH.write_text(json.dumps(cache))
    return h


def neighbours(day: str, slot: int) -> list[dict]:
    """Os outros vídeos do canal de D-3 a D+3 (com o que se sabe de cada um)."""
    d0 = date.fromisoformat(day)
    hist = {(h["date"], int(h["slot"])): h for h in O.load_history()}
    out = []
    for k in range(-WINDOW_DAYS, WINDOW_DAYS + 1):
        d = (d0 + timedelta(days=k)).isoformat()
        vm, sm, scm = _video_meta(d), _seo(d), _script(d)
        for n in sorted(set(vm) | set(scm)):
            if d == day and n == slot:
                continue
            h = hist.get((d, n), {})
            sc = scm.get(n, {})
            out.append({"date": d, "slot": n, "title": sc.get("title") or h.get("title", ""),
                        "seo_title": ((sm.get(n) or {}).get("youtube") or {}).get("title") or h.get("seo_title", ""),
                        "cover": ((sm.get(n) or {}).get("tiktok") or {}).get("cover_text", ""),
                        "hook": sc.get("hook") or h.get("hook", ""),
                        "hook_type": sc.get("hook_type") or h.get("hook_type"),
                        "structure": sc.get("structure") or h.get("structure"),
                        "variant": (vm.get(n) or {}).get("visual_variant"),
                        "music": ((vm.get(n) or {}).get("audio") or {}).get("music"),
                        "by": (vm.get(n) or {}).get("rendered_by"), "first": None})
    return out


def R(name, ok, detail="", area="seo", severity="fail"):
    return {"name": name, "ok": bool(ok), "detail": detail, "area": area, "severity": severity}


def channel_checks(day: str, slot: int) -> tuple[list[dict], dict, list[dict]]:
    me_v = _video_meta(day).get(slot, {})
    me_sc = _script(day).get(slot, {})
    me_seo = _seo(day).get(slot, {})
    me = {"title": me_sc.get("title", ""), "seo_title": (me_seo.get("youtube") or {}).get("title", ""),
          "cover": (me_seo.get("tiktok") or {}).get("cover_text", ""), "hook": me_sc.get("hook", ""),
          "hook_type": me_sc.get("hook_type"), "structure": me_sc.get("structure"),
          "variant": me_v.get("visual_variant"), "music": (me_v.get("audio") or {}).get("music"),
          "by": me_v.get("rendered_by"), "first": first_hash(day, slot)}
    nb = neighbours(day, slot)
    same_day = [x for x in nb if x["date"] == day]
    res = []
    q = qa_item(day, slot)
    f = mp4(day, slot)
    res.append(R("aprovado pelo QA para este arquivo", q.get("status") == "pass" and f.exists()
                 and q.get("sha256") == checks.sha256(f), f"QA: {q.get('status')}", "gate"))

    # títulos (YouTube) — o perfil do canal mostra todos lado a lado
    best = max(nb, key=lambda x: O.text_sim(me["seo_title"], x["seo_title"]), default=None)
    if best:
        sim = O.text_sim(me["seo_title"], best["seo_title"])
        res.append(R("título diferente dos vizinhos", sim < 0.6,
                     f"{sim:.2f} com {best['date']} s{best['slot']}: {best['seo_title']!r}", "seo",
                     "fail" if sim >= 0.6 else "warn") if sim >= 0.45 else R("título diferente dos vizinhos", True))
    sk = max(same_day, key=lambda x: O.skel_sim(me["seo_title"], x["seo_title"]), default=None)
    if sk:
        s = O.skel_sim(me["seo_title"], sk["seo_title"])
        res.append(R("molde do título diferente dos outros do dia", s < 0.8,
                     f"{s:.2f} com s{sk['slot']}: {sk['seo_title']!r}", "seo", "fail" if s >= 0.8 else "warn")
                   if s >= 0.65 else R("molde do título diferente dos outros do dia", True))
    cv = max(nb, key=lambda x: O.text_sim(me["cover"], x["cover"]), default=None)
    if cv and me["cover"]:
        s = O.text_sim(me["cover"], cv["cover"])
        res.append(R("capa do TikTok diferente das vizinhas", s < 0.6, f"{s:.2f} com {cv['date']} s{cv['slot']}: "
                     f"{cv['cover']!r}", "seo", "warn"))
    # ganchos
    hk = max(nb, key=lambda x: O.text_sim(me["hook"], x["hook"]), default=None)
    if hk and me["hook"]:
        s = O.text_sim(me["hook"], hk["hook"])
        res.append(R("gancho diferente dos vizinhos", s < 0.5, f"{s:.2f} com {hk['date']} s{hk['slot']}: {hk['hook'][:90]!r}",
                     "value", "fail" if s >= 0.5 else "warn") if s >= 0.35 else R("gancho diferente dos vizinhos", True))
    combo = [x for x in same_day if x["hook_type"] and x["hook_type"] == me["hook_type"] and x["structure"] == me["structure"]]
    res.append(R("gancho+estrutura únicos no dia", not combo,
                 f"{me['hook_type']}/{me['structure']} igual a " + ", ".join(f"s{x['slot']}" for x in combo), "value", "warn"))
    # visual e som — o mesmo dia não pode parecer feito em série
    same_var = [x for x in same_day if me["variant"] and x["variant"] == me["variant"]]
    res.append(R("estilo visual variado no dia", len(same_var) < 2,
                 f"estilo {me['variant']} também em " + ", ".join(f"s{x['slot']}" for x in same_var), "visual", "warn"))
    adj = [x for x in same_day if abs(x["slot"] - slot) == 1]
    res.append(R("música diferente do vídeo vizinho", not any(me["music"] and x["music"] == me["music"] for x in adj),
                 f"{me['music']} igual ao " + ", ".join(f"s{x['slot']}" for x in adj if x["music"] == me["music"]), "visual", "warn"))
    if f.exists():
        import blackscan
        try:
            hits = blackscan.scan_cached(f)
            res.append(R("sem mancha preta no vídeo inteiro (4 quadros/s)", not hits,
                         "mancha preta em " + blackscan.describe(hits), "visual"))
        except Exception as e:  # noqa: BLE001
            res.append(R("sem mancha preta no vídeo inteiro (4 quadros/s)", False, f"varredura falhou: {e}", "visual", "warn"))
    if me["first"]:
        close = []
        for x in nb:
            h = first_hash(x["date"], x["slot"])
            if h and O.ham(me["first"], h) <= 8:
                close.append(f"{x['date']} s{x['slot']} ({O.ham(me['first'], h)})")
        res.append(R("primeiro quadro (o que aparece no feed) não repete outro", not close,
                     "quase igual a " + ", ".join(close), "visual", "warn"))
    return res, me, nb


def day_strip(day: str) -> str | None:
    """Uma imagem com os vídeos do dia lado a lado (quadro de 1 s, do meio e do fim): como o canal aparece."""
    from PIL import Image, ImageDraw, ImageFont
    vm = _video_meta(day)
    if not vm:
        return None
    W, H, LAB = 216, 384, 28
    slots = sorted(vm)
    sheet = Image.new("RGB", (W * len(slots), (H + LAB) * 3), (24, 24, 24))
    dr = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype(str(AGENTES / "criador-de-videos/assets/fonts/Montserrat-ExtraBold.ttf"), 15)
    except Exception:  # noqa: BLE001
        font = ImageFont.load_default()
    tmp = DATA / "frames"
    tmp.mkdir(parents=True, exist_ok=True)
    for j, n in enumerate(slots):
        f = mp4(day, n)
        dur = float(vm[n].get("duration_sec") or 60)
        for r, t in enumerate((1.0, dur / 2, max(0.0, dur - 1.0))):
            p = tmp / f"{day}-s{n}-strip{r}.jpg"
            try:
                media.frame_at(f, t, p, 270)
                sheet.paste(Image.open(p).convert("RGB").resize((W, H)), (j * W, r * (H + LAB) + LAB))
            except Exception:  # noqa: BLE001
                pass
            dr.text((j * W + 5, r * (H + LAB) + 5), f"s{n} · {t:.0f}s · {vm[n].get('visual_variant', '')}",
                    fill=(255, 230, 120), font=font)
    out = REVIEWS / day / "strip.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=85)
    return str(out)


# ------------------------------------------------------------------ comandos
def cmd_check(day: str, slot: int) -> None:
    if not acquire(day, slot):
        sys.exit(f"{day} slot {slot}: em revisão final por outra sessão; pule.")
    res, me, nb = channel_checks(day, slot)
    f = mp4(day, slot)
    it = rev_item(day, slot)
    it.update({"slot": slot, "title": me["seo_title"] or me["title"], "sha256": checks.sha256(f) if f.exists() else None,
               "checked_at": now(), "checks": res, "strip": day_strip(day), "rendered_by": me["by"],
               "qa_reviewed_by": qa_item(day, slot).get("reviewed_by")})
    if it.get("result") and it.get("verdict_sha256") != it["sha256"]:
        it.pop("result", None)
    save_item(day, it)
    bad = [r for r in res if not r["ok"]]
    gate = next(r for r in res if r["area"] == "gate")
    print(f"{day} slot {slot}: {it['title']}  ({len(res) - len(bad)}/{len(res)} ok)")
    for r in bad:
        print(f"   {'REPROVA' if r['severity'] == 'fail' else 'aviso  '} [{r['area']}] {r['name']}: {r['detail']}")
    if not gate["ok"]:
        release(day, slot)
        print("   -> não está aprovado pelo QA para este MP4: nada a revisar agora (o QA cuida primeiro).")
        return
    print(f"\n-> python revisor.py review --date {day} --slot {slot}")


def cmd_review(day: str, slot: int) -> None:
    if not acquire(day, slot):
        sys.exit(f"{day} slot {slot}: em revisão final por outra sessão; pule.")
    it = rev_item(day, slot)
    if not it.get("checks"):
        sys.exit("Rode revisor.py check antes.")
    q = qa_item(day, slot)
    c = checks.Ctx(day, slot)
    seo = c.seo or {}
    p = yt_post(day, slot)
    print("=" * 100)
    print(f"REVISÃO FINAL — {day} slot {slot} — {it.get('title')}")
    print(f"Criado por {it.get('rendered_by')} · aprovado pelo {q.get('reviewed_by') or 'QA'} · "
          + (f"YouTube: {p['state']} para {p.get('local_time', '')[:16]} (Nova York)" if p else "ainda não subiu"))
    print("\n1) Este vídeo, quadro a quadro (abra cada folha com Read e OLHE):")
    for s in q.get("contact_sheets", []):
        print("    ", s)
    print("2) O dia inteiro lado a lado (como o perfil do canal vai parecer):\n    ", it.get("strip"))
    print("\nSEO:")
    print("   YouTube:", (seo.get("youtube") or {}).get("title"))
    print("  ", ((seo.get("youtube") or {}).get("description") or "").replace("\n", " / ")[:600])
    print("   TikTok :", ((seo.get("tiktok") or {}).get("caption") or "").replace("\n", " / "),
          "| capa:", (seo.get("tiktok") or {}).get("cover_text"))
    print("\nFala completa:\n  ", c.narr_text or c.script_text)
    fc = (c.script or {}).get("fact_checks") or []
    if fc:
        print("\nFatos que o roteiro diz ter checado:")
        for x in fc[:8]:
            print("   -", x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)[:200])
    _, me, nb = channel_checks(day, slot)
    print("\nOs outros vídeos do canal de D-3 a D+3 (o seu tem de se destacar no meio deles):")
    for x in nb:
        print(f"   {x['date']} s{x['slot']} [{x['hook_type']}/{x['structure']} · {x['variant']}] {x['seo_title']}"
              f" | gancho: {x['hook'][:70]}")
    bad = [r for r in it["checks"] if not r["ok"]]
    if bad:
        print("\nO automático do canal achou:")
        for r in bad:
            print(f"   - [{r['severity']}/{r['area']}] {r['name']}: {r['detail']}")
    print("""
Julgue como o espectador que rola o perfil (REVISOR.md):
  visual: gancho visual forte no 1º segundo; o dia não parece feito em série; nada quebrado que o QA deixou passar.
  seo:    título/capa honestos e distintos dos vizinhos; promete só o que o vídeo entrega; inglês natural.
  value:  em 3 s dá vontade de ficar; a lição concreta chega antes do fim; números plausíveis; não é re-skin
          de outro vídeo da semana; final fecha (não corta no meio).""")
    print(f"\nDepois: python revisor.py verdict --date {day} --slot {slot} --visual pass|fail --seo pass|fail "
          f"--value pass|fail [--bad-shots 3,7] --notes \"...\"")


def _to_qa(day: str, slot: int, v: dict) -> None:
    """Reprovação do Revisor entra no item do QA como `final_review` (decide() a trata como uma revisão
    reprovada) -> needs_review -> qa.py fix manda refazer."""
    import qa as QA
    s = QA.load_summary(day)
    it = QA.item_of(s, slot)
    it["final_review"] = v
    QA.decide(it)
    QA.save_summary(day, s, [slot])
    FEEDBACK.mkdir(parents=True, exist_ok=True)
    for ag in it.get("responsible", []):
        with open(FEEDBACK / f"{ag}.jsonl", "a") as fh:
            fh.write(json.dumps({"date": day, "slot": slot, "at": now(), "from": "revisor-geral",
                                 "reasons": it.get("reasons_by_agent", {}).get(ag) or it.get("reasons"),
                                 "title": it.get("title")}, ensure_ascii=False) + "\n")


PULL_MIN_HOURS = 30   # agendado que vai ao ar antes disso não é retirado (salvo --severe)


def _lesson(day: str, slot: int, v: dict) -> None:
    """Reprovação que não volta para refação: vira lição no feedback de cada agente responsável."""
    FEEDBACK.mkdir(parents=True, exist_ok=True)
    who = [ag for k, ag in (("visual", "video_creator"), ("seo", "seo"), ("value", "scriptwriter")) if v.get(k) == "fail"]
    for ag in who:
        with open(FEEDBACK / f"{ag}.jsonl", "a") as fh:
            fh.write(json.dumps({"date": day, "slot": slot, "at": now(), "from": "revisor-geral", "kind": "lesson",
                                 "reasons": [f"Revisor Geral: {v.get('notes')}" + (f" (tomadas {v.get('bad_shots')})"
                                             if v.get("bad_shots") else "")]}, ensure_ascii=False) + "\n")


def cmd_verdict(a) -> None:
    if not acquire(a.date, a.slot):
        sys.exit("em revisão final por outra sessão; não dê veredito.")
    it = rev_item(a.date, a.slot)
    f = mp4(a.date, a.slot)
    if not it.get("sha256"):
        sys.exit("Rode revisor.py check antes.")
    cur = checks.sha256(f)
    if cur != it["sha256"]:
        sys.exit("O MP4 mudou depois do check: rode revisor.py check de novo.")
    if qa_item(a.date, a.slot).get("status") != "pass":
        sys.exit("O QA não aprovou este arquivo (mudou depois?): nada a fazer; o QA cuida primeiro.")
    fails = [k for k in ("visual", "seo", "value") if getattr(a, k) == "fail"]
    if fails and not (a.notes or "").strip():
        sys.exit("Reprovação precisa de --notes (é a ordem para quem refaz).")
    bad = [int(x) for x in (a.bad_shots or "").replace(" ", "").split(",") if x.strip().isdigit()]
    v = {"visual": a.visual, "seo": a.seo, "value": a.value, "notes": a.notes or "", "bad_shots": bad,
         "sha256": cur, "at": now(), "by": WORKER}
    it.update(result="fail" if fails else "pass", notes=a.notes or "", verdict=v, verdict_sha256=cur, reviewed_at=now())
    save_item(a.date, it)
    print(f"{a.date} slot {a.slot}: revisão final {it['result'].upper()}" + (f" — {a.notes}" if fails else ""))
    if fails:
        p = yt_post(a.date, a.slot)
        soon = (datetime.now(timezone.utc) + timedelta(hours=PULL_MIN_HOURS)).isoformat(timespec="seconds")
        if p and p.get("state") == "scheduled" and (p.get("publish_at_utc") or "") <= soon and not a.severe:
            # vai ao ar logo: tirar agora abriria um buraco no dia (não há tempo de refazer e subir de novo).
            # Fica agendado; o motivo vai como lição para quem fez (causa raiz). --severe força a retirada.
            _lesson(a.date, a.slot, v)
            print(f"   -> vai ao ar em menos de {PULL_MIN_HOURS} h: fica agendado (5 por dia); lição enviada a "
                  "quem fez. Use --severe para tirar mesmo assim (erro grave: áudio errado, informação falsa).")
            release(a.date, a.slot)
            return
        _to_qa(a.date, a.slot, v)
        print("   -> devolvido ao QA (needs_review); o qa.py fix do QA 1 manda refazer.")
        if p and p.get("state") == "scheduled" and (p.get("publish_at_utc") or "") > now():
            r = subprocess.run([sys.executable, "publisher.py", "pull", "--date", a.date, "--slot", str(a.slot),
                                "--reason", f"Revisor Geral: {a.notes}"[:300]], cwd=AGENTES / "publicador",
                               capture_output=True, text=True)
            print("   -> Publicador:", (r.stdout or r.stderr).strip()[:400])
        elif p:
            print("   -> já está no ar: fica (nunca apagar o que já foi publicado); o motivo vira lição para a equipe.")
    release(a.date, a.slot)


def cmd_status(day: str | None) -> None:
    t = datetime.now(timezone.utc).date()
    days = [day] if day else [(t + timedelta(days=i)).isoformat() for i in range(0, BUFFER_DAYS + 1)]
    for d in days:
        qs = load(QCFG.QA_DIR / f"{d}.json") or {}
        rows = []
        for q in qs.get("items", []):
            n = int(q["slot"])
            st, notes = final_status(d, n)
            rows.append(f"   slot {n}: {st:<8} (QA {q.get('status')})  {q.get('title')}" + (f" — {notes}" if st == "fail" else ""))
        ok = sum(1 for r in rows if ": pass " in r)
        print(f"{d}: {ok}/{len(rows)} com revisão final OK")
        print("\n".join(rows))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("queue")
    sub.add_parser("next")
    for name in ("check", "review", "verdict", "release"):
        p = sub.add_parser(name)
        p.add_argument("--date", required=True)
        p.add_argument("--slot", type=int, required=True)
        if name == "verdict":
            for k in ("visual", "seo", "value"):
                p.add_argument(f"--{k}", choices=["pass", "fail"], required=True)
            p.add_argument("--bad-shots", default="")
            p.add_argument("--notes", default="")
            p.add_argument("--severe", action="store_true",
                           help="tira do ar mesmo se vai ao ar em < 30 h (áudio errado, informação falsa, algo ofensivo)")
    p = sub.add_parser("status")
    p.add_argument("--date")
    a = ap.parse_args()
    if a.cmd == "queue":
        q = queue()
        print("\n".join(f"{d} {n}   ({w})" for d, n, w in q) or "fila vazia")
    elif a.cmd == "next":
        q = queue()
        if q:
            print(f"{q[0][0]} {q[0][1]}")
    elif a.cmd == "check":
        cmd_check(a.date, a.slot)
    elif a.cmd == "review":
        cmd_review(a.date, a.slot)
    elif a.cmd == "verdict":
        cmd_verdict(a)
    elif a.cmd == "release":
        release(a.date, a.slot, force=True)
        print("reserva liberada")
    else:
        cmd_status(a.date)


if __name__ == "__main__":
    main()
