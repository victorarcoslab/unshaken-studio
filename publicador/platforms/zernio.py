"""TikTok via Zernio (zernio.com): ferramenta já aprovada pelo TikTok, plano grátis com 2 contas e API.

A nuvem sobe o vídeo (upload pré-assinado) e cria o post agendado; quem publica na hora é o Zernio.
Docs: https://docs.zernio.com (posts/create-post, guides/media-uploads, platforms/tiktok).
"""
from __future__ import annotations
import uuid
from datetime import datetime, timezone
from pathlib import Path

import requests

import config as C

API = "https://zernio.com/api/v1"


class ZernioError(RuntimeError):
    pass


def _h() -> dict:
    return {"Authorization": f"Bearer {C.ZERNIO_API_KEY}"}


def _req(method: str, path: str, **kw) -> dict:
    r = requests.request(method, API + path, headers={**_h(), **kw.pop("headers", {})}, timeout=60, **kw)
    try:
        j = r.json()
    except ValueError:
        j = {"raw": r.text[:300]}
    if r.status_code >= 400:
        raise ZernioError(f"{method} {path}: HTTP {r.status_code} {j}")
    return j


def accounts() -> list[dict]:
    return _req("GET", "/accounts").get("accounts", [])


def tiktok_account_id() -> str:
    if C.ZERNIO_TT_ACCOUNT:
        return C.ZERNIO_TT_ACCOUNT
    tts = [a for a in accounts() if a.get("platform") == "tiktok"]
    if not tts:
        raise ZernioError("nenhuma conta TikTok conectada no Zernio")
    return tts[0]["_id"]


def creator_info(account_id: str) -> dict:
    return _req("GET", f"/accounts/{account_id}/tiktok/creator-info", params={"mediaType": "video"})


def upload(video: Path) -> str:
    j = _req("POST", "/media/presign", json={"filename": video.name, "contentType": "video/mp4",
                                              "size": video.stat().st_size})
    with open(video, "rb") as f:
        r = requests.put(j["uploadUrl"], data=f, headers={"Content-Type": "video/mp4"}, timeout=600)
    if r.status_code >= 400:
        raise ZernioError(f"upload do vídeo falhou: HTTP {r.status_code} {r.text[:200]}")
    return j["publicUrl"]


def schedule(video: Path, caption: str, publish_at: datetime) -> dict:
    acc = tiktok_account_id()
    url = upload(video)
    body = {
        "content": caption[:2200],
        "mediaItems": [{"type": "video", "url": url}],
        "platforms": [{"platform": "tiktok", "accountId": acc}],
        "scheduledFor": publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
        "timezone": "UTC",
        "tiktokSettings": {"privacy_level": C.TT_PRIVACY, "allow_comment": True, "allow_duet": True,
                           "allow_stitch": True, "content_preview_confirmed": True,
                           "express_consent_given": True, "video_cover_timestamp_ms": 1000},
    }
    j = _req("POST", "/posts", json=body, headers={"Idempotency-Key": str(uuid.uuid4())})
    post = j.get("post", j)
    return {"id": post.get("_id"), "status": post.get("status")}


def cancel(post_id: str) -> None:
    """Cancela um post ainda agendado (vídeo reprovado antes de ir ao ar). Publicado nunca é apagado."""
    st = post_status(post_id)
    if st.get("status") == "published" or st.get("url"):
        raise ZernioError("já publicado")
    _req("DELETE", f"/posts/{post_id}")


def post_status(post_id: str) -> dict:
    post = _req("GET", f"/posts/{post_id}").get("post", {})
    plat = next((p for p in post.get("platforms", []) if p.get("platform") == "tiktok"), {})
    return {"status": post.get("status"), "platform_status": plat.get("status"),
            "url": plat.get("platformPostUrl"), "error": plat.get("error") or plat.get("errorMessage")}


def analytics() -> list[dict]:
    """Métricas dos posts do TikTok (também os postados à mão, que o Zernio sincroniza)."""
    out, page = [], 1
    while True:
        j = _req("GET", "/analytics", params={"page": page})
        out += j.get("posts", [])
        pg = j.get("pagination") or {}
        if not pg or page >= (pg.get("pages") or pg.get("totalPages") or 1):
            return out
        page += 1
