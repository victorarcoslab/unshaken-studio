#!/usr/bin/env python3
"""Rodízio de títulos a cada 3 dias (pedido do dono em 2026-12-03: "mude o título também a cada 3 dias, todos os
vídeos", no YouTube e no TikTok). Grátis: Gemini (texto) + API do YouTube + API do Zernio. Sem Claude.

A cada bloco de 3 dias vale uma FÓRMULA de título diferente (pergunta, número na frente, história, ...).
- YouTube: todo vídeo já no ar recebe um título novo na fórmula do bloco (videos.update, 50 unidades da cota cada;
  no máximo TITULOS_MAX por rodada, os mais novos primeiro; cada vídeo troca no máximo uma vez por bloco).
- TikTok: legenda de post já publicado não pode ser editada (nem pela API do TikTok nem pelo Zernio). O equivalente:
  os posts ainda AGENDADOS no Zernio ganham a primeira linha da legenda reescrita na fórmula do bloco.
Os títulos usados ficam em data/titulos.json (nunca repete um título que o vídeo já teve).

    python titulos.py run [--max 40] [--dry]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

EPOCH = date(2026, 12, 4)
DIAS = 3
FORMULAS = [
    ("question", "a curiosity question the video answers (ends with '?')"),
    ("number", "starts with the most striking number from the story (keep it exact)"),
    ("story", "a mini story in past tense: who did what, and the twist (third person, first name)"),
    ("how", "starts with 'How' and promises the lesson, plain and concrete"),
    ("mistake", "frames it as a mistake, warning or trap people fall into"),
    ("pov", "starts with 'POV:' and puts the viewer in the character's shoes"),
    ("punchy", "very short and punchy, at most 6 words, no colon"),
]
STATE = HERE / "data" / "titulos.json"
MAXLEN = 90


def bloco(d: date | None = None) -> int:
    d = d or datetime.now(timezone.utc).date()
    return (d - EPOCH).days // DIAS


def formula(offset: int = 0, d: date | None = None) -> tuple[str, str]:
    return FORMULAS[(bloco(d) + offset) % len(FORMULAS)]


def _clean(t: str) -> str:
    t = re.sub(r"\s+", " ", str(t or "")).strip().strip('"').strip()
    return t[:MAXLEN].rstrip()


def novos_titulos(items: list[dict], form: tuple[str, str], ask_json, canal: str) -> dict[str, str]:
    """items = [{"id", "title", "about", "used": [...]}] -> {id: título novo}. Lotes de 15 por chamada do Gemini."""
    out: dict[str, str] = {}
    for i in range(0, len(items), 15):
        lote = items[i:i + 15]
        system = (f"You rename videos of the English YouTube/TikTok channel \"{canal}\". Write ONE new title per video "
                  f"in this style: {form[1]}. Rules: same facts as the old title (never invent numbers, names or "
                  f"results; keep every number exactly), English, natural, at most 80 characters, no emojis, no "
                  f"hashtags, no ALL CAPS sentences (one emphasized word in caps is fine), not clickbait that the "
                  f"video does not deliver, clearly different wording from the old title and from the 'used' titles. "
                  f"Return JSON {{\"titles\": {{\"<id>\": \"<new title>\"}}}}.")
        user = json.dumps([{k: x.get(k) for k in ("id", "title", "about", "used")} for x in lote], ensure_ascii=False)
        try:
            j = ask_json(system, user)
        except Exception as e:  # noqa: BLE001
            print(f"[títulos] Gemini falhou: {str(e)[:200]}", flush=True)
            continue
        got = (j or {}).get("titles") or {}
        for x in lote:
            t = _clean(got.get(x["id"], ""))
            low = {u.lower() for u in x.get("used") or []} | {str(x.get("title", "")).lower()}
            nums_old = set(re.findall(r"\d[\d,.]*", x.get("title", "")))
            nums_new = set(re.findall(r"\d[\d,.]*", t))
            if not t or t.lower() in low or len(t) < 12 or (nums_new - nums_old):
                continue                                     # vazio, repetido ou com número inventado: fica como está
            out[x["id"]] = t
    return out


# ------------------------------------------------------------------ YouTube
def yt_set_title(video_id: str, title: str, headers: dict) -> bool:
    import requests
    api = "https://www.googleapis.com/youtube/v3/videos"
    r = requests.get(api, params={"part": "snippet", "id": video_id}, headers=headers, timeout=30)
    r.raise_for_status()
    items = r.json().get("items") or []
    if not items:
        return False                                         # apagado ou trocado por outro envio
    sn = items[0]["snippet"]
    body = {"id": video_id, "snippet": {k: sn[k] for k in ("title", "description", "tags", "categoryId",
                                                            "defaultLanguage", "defaultAudioLanguage") if k in sn}}
    body["snippet"]["title"] = title
    r = requests.put(api, params={"part": "snippet"}, headers={**headers, "Content-Type": "application/json"},
                     json=body, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:200]}")
    return True


def run(maximo: int, dry: bool) -> int:
    import config as C
    from platforms import youtube as yt
    posts_f = HERE / "data" / "posts.json"
    posts = json.loads(posts_f.read_text()) if posts_f.exists() else []
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    b = bloco()
    cj = HERE.parent / "longo" / "canal.json"
    cjd = json.loads(cj.read_text()) if cj.exists() else {}
    canal = os.environ.get("CANAL_NOME") or cjd.get("nome") or "this channel"
    form = formula(int(os.environ.get("TITULOS_OFFSET", "3" if cjd.get("rodizio") == "c2" else "0")))
    now = datetime.now(timezone.utc)
    sys.path.insert(0, str(HERE.parent / "nuvem"))
    from llm import ask_json                                  # nuvem/llm.py (Gemini grátis)

    def pub(p):
        try:
            return datetime.fromisoformat(p["publish_at_utc"].replace("Z", "+00:00"))
        except Exception:  # noqa: BLE001
            return None

    # YouTube: no ar (hora de publicação já passou), ainda não renomeado neste bloco, mais novos primeiro
    yts = [p for p in posts if p.get("platform") == "youtube" and p.get("platform_id") and not p.get("mock")
           and p.get("state") in ("scheduled", "published") and pub(p) and pub(p) < now - timedelta(days=3)
           and st.get(p["key"], {}).get("bloco") != b and not st.get(p["key"], {}).get("sumiu")]
    yts.sort(key=lambda p: pub(p), reverse=True)
    yts = yts[:maximo]
    # TikTok: ainda agendado no Zernio, faltando mais de 40 min
    tts = [p for p in posts if p.get("platform") == "tiktok" and p.get("via") == "zernio" and p.get("zernio_id")
           and p.get("state") == "scheduled" and pub(p) and pub(p) > now + timedelta(minutes=40)
           and st.get(p["key"], {}).get("bloco") != b]
    print(f"[títulos] bloco {b}, fórmula '{form[0]}': {len(yts)} no YouTube, {len(tts)} agendados no TikTok", flush=True)
    items = []
    for p in yts + tts:
        s = st.get(p["key"], {})
        cur = s.get("atual") or p.get("title", "")
        about = (p.get("caption") or "").split("\n")[0][:200]
        items.append({"id": p["key"], "title": cur, "about": about, "used": s.get("usados", [])[-6:]})
    new = novos_titulos(items, form, ask_json, canal) if items else {}
    ok = 0
    headers = None
    for p in yts:
        t = new.get(p["key"])
        if not t:
            continue
        s = st.setdefault(p["key"], {"usados": [p.get("title", "")]})
        if dry:
            print(f"  [teste] YT {p['platform_id']}: {s.get('atual') or p.get('title')!r} -> {t!r}"); continue
        try:
            headers = headers or yt._h()
            if not yt_set_title(p["platform_id"], t, headers):
                s["sumiu"] = True
                continue
        except Exception as e:  # noqa: BLE001
            print(f"  YT {p['platform_id']}: falhou ({str(e)[:160]})", flush=True)
            if "quota" in str(e).lower():
                break
            continue
        s.update(bloco=b, atual=t, formula=form[0], quando=now.isoformat())
        s.setdefault("usados", []).append(t)
        ok += 1
    for p in tts:
        t = new.get(p["key"])
        if not t:
            continue
        lines = (p.get("caption") or t).split("\n")
        lines[0] = t
        cap = "\n".join(lines)[:2200]
        if dry:
            print(f"  [teste] TT {p['zernio_id']}: {p.get('caption', '').splitlines()[0][:80]!r} -> {t!r}"); continue
        try:
            from platforms import zernio as zn
            zn._req("PUT", f"/posts/{p['zernio_id']}", json={"content": cap})
        except Exception as e:  # noqa: BLE001
            print(f"  TT {p['zernio_id']}: falhou ({str(e)[:160]})", flush=True)
            continue
        p["caption"] = cap
        s = st.setdefault(p["key"], {"usados": [p.get("title", "")]})
        s.update(bloco=b, atual=t, formula=form[0], quando=now.isoformat())
        s.setdefault("usados", []).append(t)
        ok += 1
    if not dry:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1))
        if tts:
            posts_f.write_text(json.dumps(posts, indent=1, default=str))
    print(f"[títulos] {ok} trocados", flush=True)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("--max", type=int, default=int(os.environ.get("TITULOS_MAX", "40")))
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    try:   # liga/desliga: "titulos" em nuvem/modo.json (desligado em 2026-12-05: metadado rotativo pesa na revisão do YouTube)
        if json.loads((HERE.parent / "nuvem" / "modo.json").read_text()).get("titulos") is False:
            print("[títulos] desligado em nuvem/modo.json", flush=True)
            sys.exit(0)
    except (OSError, ValueError):
        pass
    sys.exit(run(a.max, a.dry))
