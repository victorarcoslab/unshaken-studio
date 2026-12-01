"""Coleta: lê o histórico do Publicador (posts.json) e, para o YouTube, puxa do YouTube Analytics a curva de
retenção, views engajadas (proxy do 'arrastou pra cima'), compartilhamentos, inscritos e fontes de tráfego.
Reusa a autorização do Publicador (nada de credencial nova). TikTok: usa os números que o Publicador já mede."""
from __future__ import annotations
import json
import sys
from datetime import datetime, timedelta, timezone

import settings as S

UTC = timezone.utc


def load_posts() -> list[dict]:
    return json.loads(S.POSTS.read_text()) if S.POSTS.exists() else []


def load_metrics() -> dict:
    return json.loads(S.METRICS.read_text()) if S.METRICS.exists() else {}


def save_metrics(m: dict) -> None:
    S.DATA.mkdir(parents=True, exist_ok=True)
    tmp = S.METRICS.with_suffix(".tmp")
    tmp.write_text(json.dumps(m, indent=1))
    tmp.replace(S.METRICS)


def _publisher():
    """Importa config + cliente do YouTube do Publicador (mesmo token, mesma cota de Analytics)."""
    p = str(S.PUBLISHER)
    if p not in sys.path:
        sys.path.insert(0, p)
    import config as PC  # noqa: E402  (publicador/config.py)
    from platforms import youtube as yt  # noqa: E402
    return PC, yt


def _report(yt, params: dict) -> list[dict]:
    import requests
    r = requests.get(yt.ANALYTICS, params={"ids": "channel==MINE", **params}, headers=yt._h(), timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"{r.status_code} {r.text[:200]}")
    j = r.json()
    cols = [c["name"] for c in j.get("columnHeaders", [])]
    return [dict(zip(cols, row)) for row in j.get("rows", [])]


TOTALS = ["views", "engagedViews", "averageViewDuration", "averageViewPercentage", "likes", "comments",
          "shares", "subscribersGained", "subscribersLost"]


def youtube_deep(post: dict, yt) -> dict:
    vid = post["platform_id"]
    start = post["publish_at_utc"][:10]
    end = datetime.now(UTC).date().isoformat()
    base = {"startDate": start, "endDate": end, "filters": f"video=={vid}"}
    out: dict = {"t": datetime.now(UTC).isoformat()}
    notes = []
    metrics = list(TOTALS)
    for _ in range(2):           # engagedViews é recente; se a conta não aceitar, tenta sem
        try:
            rows = _report(yt, {**base, "metrics": ",".join(metrics)})
            out["totals"] = rows[0] if rows else {}
            break
        except RuntimeError as e:
            if "engagedViews" in metrics:
                metrics.remove("engagedViews"); notes.append("engagedViews indisponível")
            else:
                notes.append(f"totais falharam: {e}"); break
    try:
        rows = _report(yt, {**base, "dimensions": "elapsedVideoTimeRatio",
                            "metrics": "audienceWatchRatio,relativeRetentionPerformance"})
        out["curve"] = [[float(r["elapsedVideoTimeRatio"]), float(r["audienceWatchRatio"]),
                         float(r.get("relativeRetentionPerformance") or 0)] for r in rows]
    except RuntimeError as e:
        notes.append(f"curva falhou: {e}")
    try:
        rows = _report(yt, {**base, "dimensions": "insightTrafficSourceType", "metrics": "views"})
        out["traffic"] = {r["insightTrafficSourceType"]: int(r["views"]) for r in rows}
    except RuntimeError as e:
        notes.append(f"tráfego falhou: {e}")
    if notes:
        out["notes"] = notes
    return out


def collect(report: list[str]) -> dict:
    posts = load_posts()
    metrics = load_metrics()
    now = datetime.now(UTC)
    yt_posts = [p for p in posts if p.get("platform") == "youtube" and p.get("state") == "published"
                and p.get("platform_id") and not p.get("mock")]
    due = []
    for p in yt_posts:
        age_d = (now - datetime.fromisoformat(p["publish_at_utc"])).total_seconds() / 86400
        m = metrics.get(p["key"], {})
        if age_d < S.ANALYTICS_MIN_AGE_D or m.get("final"):
            continue
        last = m.get("deep", {}).get("t")
        if last and (now - datetime.fromisoformat(last)) < timedelta(hours=20):
            continue
        due.append((p, age_d))
    if due:
        try:
            PC, yt = _publisher()
            if not PC.youtube_ready():
                report.append("YouTube: Publicador ainda sem autorização — métricas profundas esperando")
                due = []
        except Exception as e:  # noqa: BLE001
            report.append(f"YouTube: não consegui carregar o cliente do Publicador ({e})")
            due = []
    for p, age_d in due:
        try:
            d = youtube_deep(p, yt)
            metrics[p["key"]] = {"deep": d, "age_d": round(age_d, 2), "final": age_d >= S.ANALYTICS_MAX_AGE_D}
        except Exception as e:  # noqa: BLE001
            report.append(f"YouTube {p['key']}: medição falhou — {str(e)[:150]}")
    if due:
        report.append(f"YouTube Analytics: {len(due)} vídeos medidos (curva de retenção, engajadas, tráfego)")
    save_metrics(metrics)
    if not yt_posts:
        report.append("nenhum vídeo publicado ainda no histórico do Publicador")
    return metrics
