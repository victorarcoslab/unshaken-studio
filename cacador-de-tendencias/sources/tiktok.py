"""Coleta de hashtags em alta do TikTok via TikTok Creative Center (TikTok One).

Não há API oficial aberta para tendências do TikTok (a Research API exige aprovação).
O Creative Center é público: abrimos a página num navegador headless (Playwright) e
lemos a resposta JSON que a própria página busca.

VERIFICADO em 2026-11-27 (navegador real):
- A página antiga redireciona para https://ads.tiktok.com/creative/creativeCenter/trends/hashtag
- Os dados vêm de POST /CreativeOne/KnowledgeAPI/GetHashtagList
- Campos: items[].hashtagName, rankIndex, publishCnt, vv (views), industryIDs, popularityCurve[{timestamp,value}]
- SEM LOGIN só aparecem as 3 primeiras hashtags do país (pagination.limit = 3).
  Para ver a lista completa é preciso uma conta TikTok for Business logada. Rode uma vez:
      python -m sources.tiktok login
  faça login você mesmo na janela que abrir, e a sessão fica salva em data/tiktok_session.json.

PALPITE: filtro por setor (industryIDs) não está mapeado ainda; usamos o filtro de
palavras-chave do nicho (config.NICHE_KEYWORDS). Vídeos populares do TikTok ainda não
são coletados nesta versão (a aba "Video" não foi mapeada).
"""
from __future__ import annotations
import sys

import config
from schema import HashtagSignal, VideoSignal

PAGE = (f"https://ads.tiktok.com/creative/creativeCenter/trends/hashtag"
        f"?countryCode={config.REGION}&period=7&region={config.REGION}")
NEEDLE = "KnowledgeAPI/GetHashtagList"
SESSION_FILE = config.DATA_DIR / "tiktok_session.json"


def _is_niche(text: str) -> bool:
    t = text.lower().replace(" ", "")
    return any(k.replace(" ", "") in t for k in config.NICHE_KEYWORDS)


def login():
    """Abre um navegador visível para VOCÊ fazer login; salva a sessão. O agente nunca vê a senha."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        ctx = browser.new_context(locale="en-US")
        page = ctx.new_page()
        page.goto(PAGE)
        input("Faça login na janela do navegador e depois aperte Enter aqui... ")
        SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
        ctx.storage_state(path=str(SESSION_FILE))
        browser.close()
    print(f"Sessão salva em {SESSION_FILE}")


def _capture(clicks: int = 8) -> list[dict]:
    from playwright.sync_api import sync_playwright
    payloads: list[dict] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(
            locale="en-US",
            storage_state=str(SESSION_FILE) if SESSION_FILE.exists() else None,
        )
        page = ctx.new_page()

        def on_response(resp):
            if NEEDLE in resp.url and resp.status == 200:
                try:
                    payloads.append(resp.json())
                except Exception:
                    pass

        page.on("response", on_response)
        page.goto(PAGE, wait_until="networkidle", timeout=60000)
        for _ in range(clicks):  # "View more" carrega a próxima página (com login)
            more = page.get_by_text("View more", exact=True)
            if not more.count():
                break
            try:
                more.first.click(timeout=3000)
                page.wait_for_timeout(1500)
            except Exception:
                break
        browser.close()
    return payloads


def collect() -> tuple[list[VideoSignal], list[HashtagSignal]]:
    best: dict[str, HashtagSignal] = {}
    total = 0
    for payload in _capture():
        for it in payload.get("items") or []:
            name = (it.get("hashtagName") or "").lower()
            if not name:
                continue
            total += 1
            h = HashtagSignal(
                platform="tiktok", tag=name,
                rank=int(it.get("rankIndex") or 0) or None,
                posts=int(it.get("publishCnt") or 0) or None,
                views=int(it.get("vv") or 0) or None,
                trend=[float(pt.get("value", 0)) for pt in it.get("popularityCurve") or []],
            )
            if name not in best or (h.rank or 999) < (best[name].rank or 999):
                best[name] = h
    if total == 0:
        raise RuntimeError("Creative Center não devolveu hashtags (página mudou?)")
    if total <= 3 and not SESSION_FILE.exists():
        print("[tiktok] aviso: sem login só vêm 3 hashtags; rode `python -m sources.tiktok login`")
    return [], [h for h in best.values() if _is_niche(h.tag)]


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "login":
        login()
    else:
        vids, tags = collect()
        print(f"{len(tags)} hashtags do nicho:", [t.tag for t in tags])
