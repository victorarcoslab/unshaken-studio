"""Coleta de Shorts em alta no nicho via YouTube Data API v3 (oficial).

Precisa de YOUTUBE_API_KEY (Google Cloud > APIs > YouTube Data API v3 > Credenciais).
Custo por coleta: 100 unidades por busca-semente + 1 unidade a cada 50 vídeos detalhados.
"""
from __future__ import annotations
import os
import re
from datetime import datetime, timedelta, timezone

import requests

import config
from schema import VideoSignal, HashtagSignal

API = "https://www.googleapis.com/youtube/v3"
HASHTAG_RE = re.compile(r"#(\w+)")


def _iso_duration_to_sec(d: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return 0
    days, h, mi, s = (int(x or 0) for x in m.groups())
    return days * 86400 + h * 3600 + mi * 60 + s


_BEARER: dict = {}


def _oauth_token() -> str | None:
    """CANAL ESTOICO: sem chave própria, usa a autorização do Publicador deste canal (escopo youtube.readonly)."""
    from pathlib import Path
    env = Path(__file__).resolve().parents[2] / "publicador" / ".env"
    if not env.exists():
        return None
    kv = dict(l.split("=", 1) for l in env.read_text().splitlines() if "=" in l and not l.lstrip().startswith("#"))
    kv = {k.strip(): v.strip().strip('"').strip("'") for k, v in kv.items()}
    if not kv.get("YOUTUBE_REFRESH_TOKEN"):
        return None
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": kv["YOUTUBE_CLIENT_ID"], "client_secret": kv["YOUTUBE_CLIENT_SECRET"],
        "refresh_token": kv["YOUTUBE_REFRESH_TOKEN"], "grant_type": "refresh_token"}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"OAuth do canal estoico recusado: {r.status_code}")
    return r.json()["access_token"]


def _get(path: str, params: dict) -> dict:
    headers = {}
    if params.get("key") == "__oauth__":
        params = {k: v for k, v in params.items() if k != "key"}
        headers = {"Authorization": f"Bearer {_BEARER['v']}"}
    r = requests.get(f"{API}/{path}", params=params, headers=headers, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"YouTube {path} HTTP {r.status_code}: {r.text[:300]}")
    return r.json()


def collect(api_key: str | None = None) -> tuple[list[VideoSignal], list[HashtagSignal]]:
    key = api_key or os.environ.get("ESTOICO_YOUTUBE_API_KEY")
    if not key:
        tok = _oauth_token()
        if not tok:
            raise RuntimeError("canal estoico sem acesso ao YouTube ainda (falta autorizar o canal Unshaken Tales no Publicador)")
        _BEARER["v"] = tok
        key = "__oauth__"

    now = datetime.now(timezone.utc)
    after = (now - timedelta(hours=config.YOUTUBE_LOOKBACK_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")

    ids: list[str] = []
    for q in config.YOUTUBE_SEED_QUERIES:
        data = _get("search", {
            "key": key, "part": "id", "type": "video", "q": f"{q} #shorts",
            "videoDuration": "short",          # < 4 min; filtramos <= 3 min depois
            "publishedAfter": after, "order": "viewCount",
            "regionCode": config.REGION, "relevanceLanguage": config.LANGUAGE,
            "maxResults": 25,
        })
        ids += [it["id"]["videoId"] for it in data.get("items", []) if it.get("id", {}).get("videoId")]
    ids = list(dict.fromkeys(ids))

    videos: list[VideoSignal] = []
    for i in range(0, len(ids), 50):
        data = _get("videos", {"key": key, "part": "snippet,statistics,contentDetails",
                               "id": ",".join(ids[i:i + 50])})
        for it in data.get("items", []):
            sn, st, cd = it["snippet"], it.get("statistics", {}), it["contentDetails"]
            lang = (sn.get("defaultAudioLanguage") or sn.get("defaultLanguage") or "en").lower()
            if not lang.startswith("en"):
                continue  # regra: só inglês
            dur = _iso_duration_to_sec(cd.get("duration", ""))
            if dur == 0 or dur > config.YOUTUBE_MAX_DURATION_SEC:
                continue
            views, likes, comments = (int(st.get(k, 0)) for k in ("viewCount", "likeCount", "commentCount"))
            pub = datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))
            hours = max((now - pub).total_seconds() / 3600, 1.0)
            text = f"{sn.get('title', '')} {sn.get('description', '')}"
            tags = {t.lower() for t in HASHTAG_RE.findall(text)}
            tags |= {t.lower().replace(" ", "") for t in sn.get("tags", [])}
            tags.discard("shorts")
            videos.append(VideoSignal(
                platform="youtube", id=it["id"], url=f"https://youtube.com/shorts/{it['id']}",
                title=sn.get("title", ""), channel=sn.get("channelTitle", ""),
                published_at=sn["publishedAt"], views=views, likes=likes, comments=comments,
                duration_sec=dur, hashtags=sorted(tags),
                views_per_hour=round(views / hours, 1),
                engagement_rate=round((likes + comments) / views, 4) if views else 0.0,
            ))

    # O YouTube não tem "hashtags em alta" públicas; derivamos dos vídeos coletados.
    counts: dict[str, int] = {}
    for v in videos:
        for t in v.hashtags:
            counts[t] = counts.get(t, 0) + v.views
    ranked = sorted(counts.items(), key=lambda kv: -kv[1])[:50]
    hashtags = [HashtagSignal(platform="youtube", tag=t, rank=i + 1, views=vw)
                for i, (t, vw) in enumerate(ranked)]
    return videos, hashtags
