"""YouTube Shorts: upload agendado (publishAt), estatísticas e retenção. Só usa requests (sem SDK do Google)."""
from __future__ import annotations
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

import requests

import config as C

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
API = "https://www.googleapis.com/youtube/v3"
ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"


class YouTubeError(RuntimeError):
    pass


def auth_url(client_id: str) -> str:
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": client_id, "redirect_uri": C.YT_REDIRECT_URI, "response_type": "code",
        "scope": " ".join(C.YT_SCOPES), "access_type": "offline", "prompt": "consent",
    })


def exchange_code(client_id: str, client_secret: str, code: str) -> dict:
    r = requests.post(TOKEN_URL, data={"code": code, "client_id": client_id, "client_secret": client_secret,
                                       "redirect_uri": C.YT_REDIRECT_URI, "grant_type": "authorization_code"},
                      timeout=30)
    if r.status_code != 200:
        raise YouTubeError(f"troca do código falhou: {r.status_code} {r.text[:300]}")
    return r.json()


_token: dict = {}


def access_token() -> str:
    if _token.get("exp", 0) > time.time() + 60:
        return _token["v"]
    r = requests.post(TOKEN_URL, data={"client_id": C.YT_CLIENT_ID, "client_secret": C.YT_CLIENT_SECRET,
                                       "refresh_token": C.YT_REFRESH_TOKEN, "grant_type": "refresh_token"},
                      timeout=30)
    if r.status_code != 200:
        raise YouTubeError(f"autorização do YouTube recusada ({r.status_code}): {r.text[:300]} — "
                           "refazer a autorização (README, passo a passo)")
    j = r.json()
    _token.update(v=j["access_token"], exp=time.time() + j.get("expires_in", 3600))
    return _token["v"]


def _h() -> dict:
    return {"Authorization": f"Bearer {access_token()}"}


def channel() -> dict:
    r = requests.get(f"{API}/channels", params={"part": "snippet,status", "mine": "true"}, headers=_h(), timeout=30)
    r.raise_for_status()
    items = r.json().get("items", [])
    if not items:
        raise YouTubeError("a conta autorizada não tem canal do YouTube")
    return items[0]


# CANAL ESTOICO (Unshaken Tales): trava de segurança. Este time NUNCA posta em outro canal.
# Os ids/nomes dos outros canais ficam só no publicador/.env (OTHER_CHANNEL_IDS, OTHER_CHANNEL_NAMES, separados por
# vírgula) e o id esperado em YOUTUBE_EXPECTED_CHANNEL_ID: nada disso vai para o repositório.
import os as _os
OUTROS_CANAIS_IDS = {x.strip() for x in _os.environ.get("OTHER_CHANNEL_IDS", "").split(",") if x.strip()}
_OUTROS_NOMES = tuple(x.strip().lower() for x in _os.environ.get("OTHER_CHANNEL_NAMES", "").split(",") if x.strip())
_ESPERADO = _os.environ.get("YOUTUBE_EXPECTED_CHANNEL_ID", "").strip()
_guard_ok: dict = {}


def guard_channel() -> dict:
    """Confere a conta autorizada antes de qualquer upload: recusa se for outro canal do escritório."""
    if _guard_ok:
        return _guard_ok
    ch = channel()
    title = ch.get("snippet", {}).get("title", "").lower()
    if ch.get("id") in OUTROS_CANAIS_IDS or any(n in title for n in _OUTROS_NOMES) or (_ESPERADO and ch.get("id") != _ESPERADO):
        raise YouTubeError(f"TRAVA: a autorização do canal estoico aponta para outro canal ({ch.get('id')} {title!r}). "
                           "Nada foi postado; refazer `auth youtube-url` escolhendo o canal Unshaken Tales.")
    _guard_ok.update(ch)
    return ch


def upload(video: Path, title: str, description: str, tags: list[str], publish_at: datetime) -> dict:
    """Sobe como privado com publicação automática em publish_at (UTC). Retorna {'id': ...}."""
    if not C.MOCK:
        guard_channel()
    body = {
        "snippet": {"title": title[:100], "description": description[:5000], "tags": tags,
                    "categoryId": C.YT_CATEGORY_ID, "defaultLanguage": "en-US", "defaultAudioLanguage": "en-US"},
        "status": {"privacyStatus": "private",
                   "publishAt": publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                   "selfDeclaredMadeForKids": False, "embeddable": True, "license": "youtube",
                   "containsSyntheticMedia": C.YT_SYNTHETIC},
    }
    size = video.stat().st_size
    r = requests.post(UPLOAD_URL, params={"uploadType": "resumable", "part": "snippet,status"},
                      headers={**_h(), "Content-Type": "application/json; charset=UTF-8",
                               "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)},
                      data=json.dumps(body), timeout=60)
    if r.status_code != 200:
        raise YouTubeError(f"início do upload falhou: {r.status_code} {r.text[:400]}")
    session = r.headers["Location"]
    chunk = 8 * 1024 * 1024
    offset = 0
    tries = 0
    with video.open("rb") as f:
        while True:
            f.seek(offset)
            data = f.read(chunk)
            end = offset + len(data) - 1
            try:
                r = requests.put(session, headers={**_h(), "Content-Length": str(len(data)),
                                                   "Content-Range": f"bytes {offset}-{end}/{size}"},
                                 data=data, timeout=300)
            except requests.RequestException as e:
                r = None
                err = str(e)
            if r is not None and r.status_code in (200, 201):
                return r.json()
            if r is not None and r.status_code == 308:
                rng = r.headers.get("Range")
                offset = int(rng.split("-")[1]) + 1 if rng else 0
                tries = 0
                continue
            tries += 1
            if tries > 5 or (r is not None and r.status_code < 500 and r.status_code != 429):
                raise YouTubeError(f"upload falhou: {getattr(r, 'status_code', err)} {getattr(r, 'text', '')[:400]}")
            time.sleep(2 ** tries)
            q = requests.put(session, headers={**_h(), "Content-Range": f"bytes */{size}", "Content-Length": "0"},
                             timeout=60)
            if q.status_code in (200, 201):
                return q.json()
            rng = q.headers.get("Range")
            offset = int(rng.split("-")[1]) + 1 if rng else 0


def stats(ids: list[str]) -> dict[str, dict]:
    out = {}
    for i in range(0, len(ids), 50):
        r = requests.get(f"{API}/videos", params={"part": "statistics,status", "id": ",".join(ids[i:i + 50])},
                         headers=_h(), timeout=30)
        r.raise_for_status()
        for it in r.json().get("items", []):
            s = it.get("statistics", {})
            out[it["id"]] = {"views": int(s.get("viewCount", 0)), "likes": int(s.get("likeCount", 0)),
                             "comments": int(s.get("commentCount", 0)),
                             "privacy": it.get("status", {}).get("privacyStatus"),
                             "upload_status": it.get("status", {}).get("uploadStatus"),
                             "rejection": it.get("status", {}).get("rejectionReason")}
    return out


def retention(ids: list[str], start: str, end: str) -> dict[str, dict]:
    """Retenção pelo YouTube Analytics (chega com 1-3 dias de atraso)."""
    if not ids:
        return {}
    r = requests.get(ANALYTICS, params={
        "ids": "channel==MINE", "startDate": start, "endDate": end, "dimensions": "video",
        "metrics": "views,averageViewDuration,averageViewPercentage,likes,subscribersGained",
        "filters": "video==" + ",".join(ids[:200]), "maxResults": 200}, headers=_h(), timeout=30)
    if r.status_code != 200:
        return {}
    cols = [c["name"] for c in r.json().get("columnHeaders", [])]
    return {row[0]: dict(zip(cols[1:], row[1:])) for row in r.json().get("rows", [])}


def unschedule(video_id: str) -> None:
    """Tira um vídeo agendado do ar antes da hora: fica privado, sem publishAt (pedido do Revisor Geral).
    Precisa do escopo youtube (ou force-ssl); com só youtube.upload o Google recusa -> YouTubeError e o
    Publicador deixa o passo para o YouTube Studio (navegador)."""
    r = requests.get(f"{API}/videos", params={"part": "status", "id": video_id}, headers=_h(), timeout=30)
    r.raise_for_status()
    items = r.json().get("items", [])
    if not items:
        raise YouTubeError("vídeo não encontrado no canal")
    st = items[0]["status"]
    if st.get("privacyStatus") == "public":
        raise YouTubeError("já está público")
    st = {k: v for k, v in st.items() if k in ("privacyStatus", "embeddable", "license", "selfDeclaredMadeForKids",
                                                  "publicStatsViewable", "containsSyntheticMedia")}
    st["privacyStatus"] = "private"
    r = requests.put(f"{API}/videos", params={"part": "status"}, headers={**_h(), "Content-Type": "application/json"},
                     data=json.dumps({"id": video_id, "status": st}), timeout=30)
    if r.status_code != 200:
        raise YouTubeError(f"{r.status_code} {r.text[:300]}")
