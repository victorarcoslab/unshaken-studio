"""TikTok (Content Posting API, postagem direta). Pronto para ligar quando a conta e o app existirem.

O TikTok não agenda pela API: o post sai na hora em que `publisher.py tick` roda depois do horário escolhido.
Apps ainda não auditados pelo TikTok só podem postar como privado (SELF_ONLY) — o publicador avisa.
"""
from __future__ import annotations
import math
import time
from pathlib import Path
from urllib.parse import urlencode

import requests

import config as C

API = "https://open.tiktokapis.com/v2"


class TikTokError(RuntimeError):
    pass


def auth_url(state: str = "studio") -> str:
    return "https://www.tiktok.com/v2/auth/authorize/?" + urlencode({
        "client_key": C.TT_CLIENT_KEY, "scope": C.TT_SCOPES, "response_type": "code",
        "redirect_uri": C.TT_REDIRECT_URI, "state": state})


def exchange_code(code: str) -> dict:
    r = requests.post(f"{API}/oauth/token/", data={
        "client_key": C.TT_CLIENT_KEY, "client_secret": C.TT_CLIENT_SECRET, "code": code,
        "grant_type": "authorization_code", "redirect_uri": C.TT_REDIRECT_URI},
        headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30)
    j = r.json()
    if "access_token" not in j:
        raise TikTokError(f"troca do código falhou: {j}")
    return j


_token: dict = {}


def access_token() -> str:
    if _token.get("exp", 0) > time.time() + 60:
        return _token["v"]
    r = requests.post(f"{API}/oauth/token/", data={
        "client_key": C.TT_CLIENT_KEY, "client_secret": C.TT_CLIENT_SECRET,
        "grant_type": "refresh_token", "refresh_token": C.TT_REFRESH_TOKEN},
        headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30)
    j = r.json()
    if "access_token" not in j:
        raise TikTokError(f"autorização do TikTok recusada: {j}")
    _token.update(v=j["access_token"], exp=time.time() + j.get("expires_in", 86400),
                  new_refresh=j.get("refresh_token"))
    return _token["v"]


def new_refresh_token() -> str | None:
    """O TikTok pode girar o refresh token; o publicador grava o novo no .env."""
    return _token.get("new_refresh")


def _post(path: str, body: dict, params: dict | None = None) -> dict:
    r = requests.post(f"{API}{path}", params=params, json=body, timeout=60,
                      headers={"Authorization": f"Bearer {access_token()}",
                               "Content-Type": "application/json; charset=UTF-8"})
    j = r.json()
    err = j.get("error", {})
    if err.get("code") not in (None, "ok"):
        raise TikTokError(f"{path}: {err}")
    return j.get("data", {})


def creator_info() -> dict:
    return _post("/post/publish/creator_info/query/", {})


def publish(video: Path, caption: str) -> dict:
    """Posta agora. Retorna {'publish_id', 'privacy'}."""
    info = creator_info()
    options = info.get("privacy_level_options", [])
    privacy = C.TT_PRIVACY if C.TT_PRIVACY in options else ("SELF_ONLY" if "SELF_ONLY" in options else options[0])
    size = video.stat().st_size
    chunk = size if size <= 64 * 1024 * 1024 else 10 * 1024 * 1024
    count = max(1, size // chunk)
    def init(priv: str) -> dict:
        return _post("/post/publish/video/init/", {
            "post_info": {"title": caption[:2200], "privacy_level": priv, "disable_comment": False,
                          "disable_duet": False, "disable_stitch": False, "video_cover_timestamp_ms": 1000,
                          "is_aigc": C.TT_AIGC},
            "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk,
                            "total_chunk_count": count}})
    try:
        data = init(privacy)
    except TikTokError as e:
        # app ainda não auditado pelo TikTok: só pode postar como privado
        if "unaudited" not in str(e) or privacy == "SELF_ONLY":
            raise
        privacy = "SELF_ONLY"
        data = init(privacy)
    url = data["upload_url"]
    with video.open("rb") as f:
        for i in range(count):
            start = i * chunk
            length = chunk if i < count - 1 else size - start
            f.seek(start)
            part = f.read(length)
            r = requests.put(url, data=part, timeout=300, headers={
                "Content-Type": "video/mp4", "Content-Length": str(length),
                "Content-Range": f"bytes {start}-{start + length - 1}/{size}"})
            if r.status_code not in (200, 201, 206):
                raise TikTokError(f"envio do pedaço {i + 1}/{count} falhou: {r.status_code} {r.text[:300]}")
    return {"publish_id": data["publish_id"], "privacy": privacy}


def publish_status(publish_id: str) -> dict:
    return _post("/post/publish/status/fetch/", {"publish_id": publish_id})


def stats(video_ids: list[str]) -> dict[str, dict]:
    out = {}
    for i in range(0, len(video_ids), 20):
        d = _post("/video/query/", {"filters": {"video_ids": video_ids[i:i + 20]}},
                  params={"fields": "id,view_count,like_count,comment_count,share_count,create_time"})
        for v in d.get("videos", []):
            out[str(v["id"])] = {"views": v.get("view_count"), "likes": v.get("like_count"),
                                 "comments": v.get("comment_count"), "shares": v.get("share_count")}
    return out
