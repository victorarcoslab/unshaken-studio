"""Publica um Short pronto no YouTube do canal (API oficial, credenciais do próprio repo; nunca Claude).

    python motor2d/publicar.py saida/<nome>.mp4 saida/<nome>.json   -> imprime o id do vídeo

Credenciais: YOUTUBE_CLIENT_ID / YOUTUBE_CLIENT_SECRET / YOUTUBE_REFRESH_TOKEN do primeiro .env que as tiver, nesta
ordem: publicador/.env, longo/.env, qualquer */.env (vêm do segredo do repo no workflow; nada é gravado no git).
"""
from __future__ import annotations
import json, os, sys
from pathlib import Path
import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CANAL = json.loads((HERE / "canal.json").read_text())


def creds() -> dict:
    for f in [ROOT / "publicador/.env", ROOT / "longo/.env", *sorted(ROOT.glob("*/.env"))]:
        if not f.exists():
            continue
        kv = {}
        for line in f.read_text().splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1); kv[k.strip()] = v.strip().strip('"').strip("'")
        if all(kv.get(k) for k in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")):
            return kv
    raise SystemExit("publicar: credenciais do YouTube não encontradas")


def token(c: dict) -> str:
    r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
        "client_id": c["YOUTUBE_CLIENT_ID"], "client_secret": c["YOUTUBE_CLIENT_SECRET"],
        "refresh_token": c["YOUTUBE_REFRESH_TOKEN"], "grant_type": "refresh_token"})
    if r.status_code != 200:
        raise SystemExit(f"publicar: token recusado {r.status_code} {r.text[:200]}")
    return r.json()["access_token"]


def main(mp4: str, meta: str):
    m = json.loads(Path(meta).read_text())
    fontes = [s for s in m.get("sources", []) if s and "fiction" not in s.lower()]
    tags = [t.strip("# ").strip() for t in m.get("tags", []) if t.strip("# ").strip()][:12]
    desc = (m.get("description", "").strip() + "\n\n"
            + ("Sources:\n" + "\n".join(f"- {s}" for s in fontes) + "\n\n" if fontes else "")
            + "Animated with code; narration by a synthetic voice.\n\n"
            + " ".join(CANAL.get("hashtags", [])) + " #shorts")
    title = m["title"].strip()[:95]
    body = {"snippet": {"title": title, "description": desc[:4900], "tags": tags, "categoryId": str(CANAL.get("categoria", "27")),
                        "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False, "embeddable": True,
                       "license": "youtube", "containsSyntheticMedia": True}}
    pa = os.environ.get("PUBLISH_AT", "").strip()
    if pa:  # sai agendado no horário do dia (produção roda em sequência)
        body["status"].update(privacyStatus="private", publishAt=pa)
    h = {"Authorization": f"Bearer {token(creds())}"}
    size = Path(mp4).stat().st_size
    r = requests.post("https://www.googleapis.com/upload/youtube/v3/videos", timeout=60,
                      params={"uploadType": "resumable", "part": "snippet,status"},
                      headers={**h, "Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": "video/mp4",
                               "X-Upload-Content-Length": str(size)}, json=body)
    if r.status_code != 200:
        raise SystemExit(f"publicar: início do upload {r.status_code} {r.text[:300]}")
    with open(mp4, "rb") as f:
        u = requests.put(r.headers["Location"], data=f, timeout=1800,
                         headers={"Content-Type": "video/mp4", "Content-Length": str(size)})
    if u.status_code not in (200, 201):
        raise SystemExit(f"publicar: upload {u.status_code} {u.text[:300]}")
    vid = u.json()["id"]
    print(f"PUBLICADO https://youtube.com/shorts/{vid}" + (f" (agendado {pa})" if pa else ""))
    return vid


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
