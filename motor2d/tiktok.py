"""Leva o Short pronto também para o TikTok do canal, pelo Zernio (zernio.com: app já aprovado pelo TikTok, API).

    python motor2d/tiktok.py saida/<nome>.mp4 saida/<nome>.json   -> imprime o id do post no Zernio

Chave: ZERNIO_API_KEY do ambiente (segredo do repo) ou do primeiro */.env que a tiver (publicador/.env vem no ENV_FILES).
Conta: ZERNIO_TIKTOK_ACCOUNT_ID, se houver; senão a conta TikTok do Zernio cujo usuário é canal.json "tiktok".
Nunca cai em outra conta: sem usuário certo, não posta. Falha aqui nunca derruba o YouTube (linha.py só avisa).
Liga/desliga: ligado.json "tiktok" (padrão true).
"""
from __future__ import annotations
import json, os, sys, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CANAL = json.loads((HERE / "canal.json").read_text())
API = "https://zernio.com/api/v1"


def _env(nome: str) -> str:
    v = os.environ.get(nome, "").strip()
    if v:
        return v
    for f in [ROOT / "publicador/.env", ROOT / "longo/.env", *sorted(ROOT.glob("*/.env"))]:
        if f.exists():
            for line in f.read_text().splitlines():
                if line.strip().startswith(nome + "="):
                    v = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if v:
                        return v
    return ""


def _req(key: str, method: str, path: str, **kw) -> dict:
    h = {"Authorization": f"Bearer {key}", **kw.pop("headers", {})}
    r = requests.request(method, API + path, headers=h, timeout=120, **kw)
    try:
        j = r.json()
    except ValueError:
        j = {"raw": r.text[:300]}
    if r.status_code >= 400:
        raise SystemExit(f"tiktok: {method} {path} HTTP {r.status_code} {str(j)[:300]}")
    return j


def conta(key: str) -> str:
    alvo = (CANAL.get("tiktok") or "").lstrip("@").lower()
    contas = [a for a in _req(key, "GET", "/accounts").get("accounts", []) if a.get("platform") == "tiktok"]
    fixo = _env("ZERNIO_TIKTOK_ACCOUNT_ID")
    if fixo:
        a = next((a for a in contas if a.get("_id") == fixo), None)
        if a and alvo and (a.get("username") or "").lower() != alvo:
            raise SystemExit(f"tiktok: conta {fixo} é @{a.get('username')}, não @{alvo}; não posto")
        return fixo
    a = next((a for a in contas if alvo and (a.get("username") or "").lower() == alvo), None)
    if not a:
        raise SystemExit(f"tiktok: conta @{alvo} não está conectada no Zernio")
    if a.get("isActive") is False or a.get("needsReconnect"):
        raise SystemExit(f"tiktok: conta @{alvo} precisa ser reconectada no Zernio")
    return a["_id"]


def legenda(m: dict) -> str:
    tags = " ".join(dict.fromkeys(CANAL.get("tiktok_hashtags") or CANAL.get("hashtags", [])))
    txt = m["title"].strip()
    d = (m.get("description") or "").strip().split("\n")[0]
    if d and d.lower() != txt.lower():
        txt += "\n\n" + d
    return (txt + "\n\n" + tags + " #fyp").strip()[:2200]


def main(mp4: str, meta: str) -> str:
    key = _env("ZERNIO_API_KEY")
    if not key:
        raise SystemExit("tiktok: sem ZERNIO_API_KEY (segredo do repo)")
    m = json.loads(Path(meta).read_text())
    acc = conta(key)
    p = Path(mp4)
    up = _req(key, "POST", "/media/presign", json={"filename": p.name, "contentType": "video/mp4", "size": p.stat().st_size})
    with open(p, "rb") as f:
        r = requests.put(up["uploadUrl"], data=f, headers={"Content-Type": "video/mp4"}, timeout=900)
    if r.status_code >= 400:
        raise SystemExit(f"tiktok: upload HTTP {r.status_code} {r.text[:200]}")
    pa = os.environ.get("PUBLISH_AT", "").strip()
    quando = (datetime.strptime(pa, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if pa
              else datetime.now(timezone.utc) + timedelta(minutes=5))
    body = {
        "content": legenda(m),
        "mediaItems": [{"type": "video", "url": up["publicUrl"]}],
        "platforms": [{"platform": "tiktok", "accountId": acc}],
        "scheduledFor": quando.strftime("%Y-%m-%dT%H:%M:%S"),
        "timezone": "UTC",
        "tiktokSettings": {"privacy_level": "PUBLIC_TO_EVERYONE", "allow_comment": True, "allow_duet": True,
                           "allow_stitch": True, "content_preview_confirmed": True, "express_consent_given": True,
                           "video_cover_timestamp_ms": 1000},
    }
    j = _req(key, "POST", "/posts", json=body, headers={"Idempotency-Key": str(uuid.uuid4())})
    post = j.get("post", j)
    print(f"TIKTOK agendado {quando:%Y-%m-%dT%H:%MZ} post {post.get('_id')} ({post.get('status')})")
    return post.get("_id") or ""


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
