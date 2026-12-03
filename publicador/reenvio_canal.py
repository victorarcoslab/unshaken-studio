"""Repostagem de Shorts parados em 0 views, no YouTube e no TikTok (regra do Victor, 2026-12-03).

YouTube: vídeo público com 0 views depois de 6 h no ar -> repostado como vídeo novo, público na hora, com título,
         descrição e tags novos (Gemini); o antigo fica privado. Motor em reenvio.py.
TikTok (Zernio): post com 0 views depois de 12 h -> repostado na hora com legenda nova. A API do TikTok não deixa
         apagar nem privar post publicado: o antigo fica marcado em posts.json ("apagar_no_tiktok") e vai no relatório.
Cada vídeo é repostado no máximo 2 vezes. O arquivo vem da pasta local (se o cache do Actions trouxe) ou da Release
`reenvio` do repositório, onde cmd_run guarda cada vídeo postado (<sha256[:16]>.mp4) por 9 dias.
Liga/desliga: "reenvio" em nuvem/modo.json (padrão ligado). Nunca usa a API do Claude.
"""
from __future__ import annotations
import json, os, subprocess, sys, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config as C
import reenvio

TAG = "reenvio"
TT_HORAS_MIN = float(os.environ.get("REENVIO_TT_HORAS_MIN", "12"))
MAX_GER = reenvio.MAX_GERACOES
SHORT_TAGS = ["shorts"]


def ligado() -> bool:
    if os.environ.get("DRY_RUN") == "1" or C.MOCK:
        return False
    try:
        return json.loads((C.AGENTES / "nuvem" / "modo.json").read_text()).get("reenvio", True) is not False
    except Exception:
        return True


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def _local(rec: dict) -> Path | None:
    """Arquivo do post na pasta local (o caminho gravado pode ser de outra máquina)."""
    v = rec.get("video") or ""
    cands = [Path(v)] if v else []
    if "/agentes/" in v:
        cands.append(C.AGENTES / v.split("/agentes/", 1)[1])
    for p in cands:
        if p.exists() and (not rec.get("sha256") or _sha(p) == rec["sha256"]):
            return p
    return None


def _sha(p: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _nome(rec: dict) -> str | None:
    return f"{rec['sha256'][:16]}.mp4" if rec.get("sha256") else None


def arquivo(rec: dict, pasta: Path) -> Path | None:
    p = _local(rec)
    if p:
        return p
    n = _nome(rec)
    if not n or not os.environ.get("GITHUB_REPOSITORY"):
        return None
    subprocess.run(["gh", "release", "download", TAG, "-p", n, "-D", str(pasta), "--clobber"],
                   capture_output=True, text=True)
    f = pasta / n
    return f if f.exists() else None


def guardar_videos(posts: list[dict], report: list[str]) -> None:
    """Guarda na Release os vídeos postados que ainda não estão lá (chamado depois de cada cmd_run)."""
    if not ligado() or not os.environ.get("GITHUB_REPOSITORY"):
        return
    try:
        tem = set(reenvio.release_assets(TAG))
        novos, vistos = [], set()
        for p in posts:
            n = _nome(p)
            if not n or n in tem or n in vistos or p.get("state") not in ("scheduled", "published"):
                continue
            f = _local(p)
            if f:
                vistos.add(n)
                novos.append((f, n))
        if not novos:
            return
        with tempfile.TemporaryDirectory() as tmp:
            arqs = []
            for f, n in novos:
                d = Path(tmp) / n
                os.link(f, d) if f.stat().st_dev == Path(tmp).stat().st_dev else __import__("shutil").copy(f, d)
                arqs.append(d)
            reenvio.guardar(TAG, arqs)
        report.append(f"reenvio: {len(novos)} vídeo(s) guardado(s) para repostagem")
    except Exception as e:  # noqa: BLE001 - nunca derruba a publicação
        report.append(f"reenvio: não guardou os vídeos ({str(e)[:150]})")


def _ctx() -> str:
    return os.environ.get("CANAL_CONTEXTO", "")


def _novo_rec(orig: dict, g: int, **kw) -> dict:
    rec = {k: v for k, v in orig.items() if k not in ("snapshots", "platform_id", "zernio_id", "url", "error",
                                                       "views_24h", "studio_pending", "reposted_as", "apagar_no_tiktok")}
    base = orig.get("repost_of") or orig["key"]
    rec.update(key=f"{base}/r{g}", repost_of=base, geracao=g, snapshots=[], created_at=_now().isoformat(), **kw)
    return rec


# ------------------------------------------------------------------------------------------------ YouTube
def youtube(posts: list[dict], report: list[str]) -> None:
    from platforms import youtube as yt
    by_id = {p["platform_id"]: p for p in posts if p["platform"] == "youtube" and p.get("platform_id")}
    nome = os.environ.get("CANAL_NOME") or yt.channel().get("snippet", {}).get("title", "")

    def buscar(vid, pasta):
        rec = by_id.get(vid)
        return arquivo(rec, pasta) if rec else None

    def anotar(reg):
        orig = by_id[reg["orig"]]
        orig.update(state="reposted", reposted_as=reg["novo"])
        posts.append(_novo_rec(orig, reg["geracao"], platform_id=reg["novo"], state="published", title=reg["titulo"],
                               publish_at_utc=reg["em"]))

    os.environ.setdefault("REENVIO_SHORT_POR", "dur")
    reenvio.SHORT_POR_TAG = False
    feitos = reenvio.rodar(yt._h, TAG, nome, _ctx(), buscar=buscar, ao_repostar=anotar,
                           geracao=lambda vid: by_id.get(vid, {}).get("geracao", 0),
                           somente={i for i, p in by_id.items() if p.get("state") in ("scheduled", "published")})
    for f in feitos:
        report.append(f"reenvio youtube: {f['orig']} -> {f.get('novo') or 'falhou: ' + f.get('erro', '')}"
                      + (f" ({f['titulo']})" if f.get("titulo") else ""))


# ------------------------------------------------------------------------------------------------ TikTok
LEGENDA = """A TikTok video got ZERO views. We are re-posting the same video, so write a NEW caption with a different
angle (not a light edit). Channel: {canal}. {ctx}
Old caption:
{old}

Rules: English; first line is a scroll-stopping hook of max 90 characters with a concrete person or number from the
video; 1 short follow-up line or question; keep any disclaimer line from the old caption (e.g. "Not financial advice.");
end with 4-6 relevant hashtags (different mix from the old ones). Max 600 characters.
Answer ONLY with JSON: {{"caption": str}}"""


def _legenda(old: str, canal: str) -> str:
    sys.path.insert(0, str(C.AGENTES / "nuvem"))
    from llm import ask_json
    for _ in range(3):
        d = ask_json("You write short-form video captions.", LEGENDA.format(canal=canal, ctx=_ctx(), old=old),
                     temperature=1.0)
        cap = str(d.get("caption", "")).strip()
        if cap and cap[:60] != old.strip()[:60]:
            return cap[:2200]
    raise RuntimeError("Gemini não deu legenda nova")


def tiktok(posts: list[dict], report: list[str]) -> None:
    if not C.zernio_ready():
        return
    from platforms import zernio as zn
    acc = zn.tiktok_account_id()
    by_z = {p["zernio_id"]: p for p in posts if p.get("zernio_id")}
    now = _now()
    canal = os.environ.get("CANAL_NOME", "")
    fila = []
    for a in zn.analytics():
        plat = next((x for x in a.get("platforms", []) if x.get("platform") == "tiktok"), {})
        if a.get("status") != "published" or not a.get("publishedAt") or plat.get("accountId") not in (acc, None):
            continue
        rec = by_z.get(a["_id"])
        if not rec or rec.get("reposted_as") or rec.get("geracao", 0) >= MAX_GER:
            continue
        m = a.get("analytics") or {}
        pub = _dt(a["publishedAt"])
        upd = _dt(m["lastUpdated"]) if m.get("lastUpdated") else now
        if (m.get("views") or 0) > 0 or now - pub < timedelta(hours=TT_HORAS_MIN) or now - pub > timedelta(days=7):
            continue
        if upd - pub < timedelta(hours=TT_HORAS_MIN - 2):   # métrica ainda não atualizada depois de horas no ar
            continue
        fila.append((rec, a))
    for i, (rec, a) in enumerate(fila[:reenvio.MAX_POR_RODADA]):
        with tempfile.TemporaryDirectory() as tmp:
            f = arquivo(rec, Path(tmp))
            if not f:
                report.append(f"reenvio tiktok: {rec['key']} sem o arquivo, não repostou")
                continue
            try:
                cap = _legenda(a.get("content") or rec.get("caption", ""), canal)
                quando = now + timedelta(minutes=5 + 20 * i)
                res = zn.schedule(f, cap, quando)
            except Exception as e:  # noqa: BLE001
                report.append(f"reenvio tiktok: {rec['key']} falhou ({str(e)[:150]})")
                continue
        g = rec.get("geracao", 0) + 1
        rec.update(reposted_as=res["id"], apagar_no_tiktok=True)
        posts.append(_novo_rec(rec, g, zernio_id=res["id"], via="zernio", state="scheduled", caption=cap,
                               publish_at_utc=quando.isoformat()))
        report.append(f"reenvio tiktok: {rec['key']} repostado às {quando:%H:%M} UTC; o post antigo (0 views) "
                      f"precisa ser apagado à mão no TikTok: {a.get('platformPostUrl') or rec.get('url') or ''}")


def rodar(posts: list[dict], report: list[str]) -> bool:
    if not ligado():
        return False
    antes = len(posts)
    for fn in (youtube, tiktok):
        try:
            fn(posts, report)
        except Exception as e:  # noqa: BLE001 - nunca derruba o tick
            report.append(f"reenvio {fn.__name__}: erro {type(e).__name__}: {str(e)[:200]}")
    return len(posts) != antes
