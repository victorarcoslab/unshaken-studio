"""Repostagem do vídeo longo que foi ao ar e continua com 0 views (regra do Victor, 2026-12-03).

Público, 0 views, entre REENVIO_HORAS_MIN (padrão 6 h) e 7 dias no ar -> o mesmo arquivo (longo/media/<data>/video.mp4,
que o cache do Actions guarda por 3 dias) sobe como vídeo NOVO, público na hora, com título, descrição e tags novos
(Gemini) e a mesma capa; o antigo fica privado. No máximo 2 repostagens por vídeo. Motor em reenvio.py.
Desliga com "reenvio": false em longo/modo.json. Roda depois de cada rodada do workflow. Nunca usa a API do Claude.
"""
from __future__ import annotations
import json, os, shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import longo as L  # noqa: E402
import reenvio  # noqa: E402


def main():
    if L.MODO.get("reenvio") is False or os.environ.get("DRY_RUN") == "1":
        print("repostagem desligada"); return
    os.environ.setdefault("GEMINI_API_KEY", L._env("GEMINI_API_KEY"))
    os.environ["REENVIO_GUARDAR"] = "0"     # o arquivo já fica no cache de mídia
    reenvio.SHORT_POR_TAG = False
    pubs = {}
    for f in sorted(L.DATA.glob("*/publicado.json")):
        e = json.loads(f.read_text())
        if e.get("video_id"):
            pubs[e["video_id"]] = (f, e)

    def buscar(vid, pasta):
        day = pubs[vid][1]["date"]
        v = L.MEDIA / day / "video.mp4"
        if not v.exists():
            return None
        c = L.MEDIA / day / "capa.jpg"
        if c.exists():
            shutil.copy(c, pasta / f"{vid}.jpg")
        return v

    def anotar(reg):
        f, e = pubs[reg["orig"]]
        e.setdefault("reenvios", []).append(reg)
        e.update(video_id=reg["novo"], title=reg["titulo"], geracao=reg["geracao"])
        f.write_text(json.dumps(e, indent=1, ensure_ascii=False))

    canal = L.CANAL.get("nome") or L.CANAL.get("name") or ""
    feitos = reenvio.rodar(L.yt_headers, "reenvio-longo", canal, json.dumps(L.CANAL, ensure_ascii=False)[:600],
                           buscar=buscar, ao_repostar=anotar, somente=set(pubs),
                           geracao=lambda vid: pubs.get(vid, (None, {}))[1].get("geracao", 0))
    print(json.dumps(feitos, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
