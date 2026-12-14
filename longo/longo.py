"""Vídeo longo diário do channel 1 (horizontal, 8 a 10 min, só YouTube). Grátis, sem Claude.

    python longo/longo.py run            # produz (e publica, se ligado) a próxima data que falta
    python longo/longo.py run --date 2026-12-05 --teste   # teste curto: 2 capítulos, não publica

Passos: tema -> roteiro (Gemini) -> narração (Kokoro "Michael") -> imagens (motor plugável, visual.py)
-> montagem (zoom lento, legendas, capítulos, trilha) -> capa -> SEO -> QA (checagens + Gemini) -> YouTube.
Tudo fica em longo/data/<data>/ (JSON, vai para o git) e longo/media/<data>/ (mídia, fora do git).
Liga/desliga em longo/modo.json. Nada é publicado se o QA reprovar ou se o motor visual não estiver aprovado.
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, shutil, subprocess, sys, time, wave
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE.parent))
import requests
from llm import ask_json, LLMError
import retencao as RET  # método de retenção do time (2026-12-05)
import visual
import rodizio                                     # rodízio a cada 3 dias: estilo, legendas e capa
import capa_historia                               # capa específica de cada história (2026-12-06)
import capa_split                                  # capa antes/depois aprovada pelo dono (2026-12-06)
_ESTILO = {"v": "traco"}

DATA, MEDIA = HERE / "data", HERE / "media"
MODO = json.loads((HERE / "modo.json").read_text())
CANAL = json.loads((HERE / "canal.json").read_text())      # tudo que é próprio do canal (tema, tom, textos fixos)
W, H, FPS = 1920, 1080, 30
WORDS_MIN, WORDS_MAX = CANAL.get("palavras", [1300, 1750])   # próprio do canal: depende da velocidade da voz
# padrão          # ~8,5 a 11 min na voz Michael (~160 palavras/min com pausas)
BANNED = CANAL.get("proibido", []) + ["free money", "get rich quick", "guaranteed return", "guaranteed profit", "risk-free", "risk free",
          "can't lose", "cannot lose", "double your money", "financial advice from", "100% safe"]
STYLE = CANAL["estilo"]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def alert(day: str, step: str, msg: str):
    DATA.mkdir(parents=True, exist_ok=True)
    with (DATA / "alertas.jsonl").open("a") as f:
        f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "date": day,
                            "step": step, "msg": msg[:1500], "resolved": False}) + "\n")
    log("ALERTA", step, msg[:300])


def jload(p: Path, default=None):
    return json.loads(p.read_text()) if p.exists() else default


def jsave(p: Path, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=1, ensure_ascii=False))


def sh(cmd: list[str], **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        raise RuntimeError(f"{cmd[0]} falhou: {r.stderr[-1500:]}")
    return r


# ---------------------------------------------------------------- YouTube
def _env(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v:
        for p in (HERE / ".env", HERE.parent / "publicador" / ".env"):
            if p.exists():
                for line in p.read_text().splitlines():
                    if line.startswith(name + "="):
                        v = line.split("=", 1)[1].strip()
    return v


_TOKEN = {"v": "", "exp": 0.0}


def yt_headers() -> dict:
    if _TOKEN["exp"] < time.time() + 60:
        r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
            "client_id": _env("YOUTUBE_CLIENT_ID"), "client_secret": _env("YOUTUBE_CLIENT_SECRET"),
            "refresh_token": _env("YOUTUBE_REFRESH_TOKEN"), "grant_type": "refresh_token"})
        if r.status_code != 200:
            raise RuntimeError(f"token do YouTube: HTTP {r.status_code}")
        _TOKEN.update(v=r.json()["access_token"], exp=time.time() + r.json().get("expires_in", 3000))
    return {"Authorization": "Bearer " + _TOKEN["v"]}


API = "https://www.googleapis.com/youtube/v3"


def channel_titles() -> list[str]:
    """Títulos de tudo que o canal já tem (Shorts e longos, agendados inclusive) para não repetir tema."""
    try:
        ch = requests.get(f"{API}/channels", params={"part": "contentDetails", "mine": "true"},
                          headers=yt_headers(), timeout=30).json()
        pl = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        out, tok = [], None
        for _ in range(8):
            r = requests.get(f"{API}/playlistItems", headers=yt_headers(), timeout=30, params={
                "part": "snippet", "playlistId": pl, "maxResults": 50, **({"pageToken": tok} if tok else {})}).json()
            out += [i["snippet"]["title"] for i in r.get("items", [])]
            tok = r.get("nextPageToken")
            if not tok:
                break
        return out
    except Exception as e:                      # sem credencial (teste local) segue só com o histórico próprio
        log("sem títulos do canal:", type(e).__name__)
        return []


def _iso_dur(s: str) -> int:
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    return sum(int(x or 0) * k for x, k in zip(m.groups(), (3600, 60, 1))) if m else 0


def short_vencedor(hist: list[dict]) -> dict | None:
    """Método das 4.000 horas, item 5: um Short do canal dos últimos 7 dias com views >= a mediana (e >= 500) dos últimos 30
    Shorts públicos vira a semente do próximo longo (mesma pergunta no título e na capa). Sem vencedor: None."""
    try:
        ch = requests.get(f"{API}/channels", params={"part": "contentDetails", "mine": "true"}, headers=yt_headers(), timeout=30).json()
        pl = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        ids, tok = [], None
        for _ in range(3):
            r = requests.get(f"{API}/playlistItems", headers=yt_headers(), timeout=30, params={
                "part": "contentDetails", "playlistId": pl, "maxResults": 50, **({"pageToken": tok} if tok else {})}).json()
            ids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
            tok = r.get("nextPageToken")
            if not tok:
                break
        vids = []
        for k in range(0, len(ids), 50):
            vids += requests.get(f"{API}/videos", headers=yt_headers(), timeout=30, params={
                "part": "snippet,statistics,contentDetails,status", "id": ",".join(ids[k:k + 50])}).json().get("items", [])
        now = datetime.now(timezone.utc)
        shorts = sorted((v for v in vids if v["status"].get("privacyStatus") == "public"
                         and 0 < _iso_dur(v["contentDetails"].get("duration", "")) <= 180),
                        key=lambda v: v["snippet"]["publishedAt"], reverse=True)[:30]
        if len(shorts) < 10:
            return None
        views = sorted(int(v["statistics"].get("viewCount", 0)) for v in shorts)
        med = (views[len(views) // 2] + views[(len(views) - 1) // 2]) / 2
        used = {h.get("origem_short") for h in hist}
        cands = [v for v in shorts if v["id"] not in used
                 and int(v["statistics"].get("viewCount", 0)) >= max(med, 500)      # piso: 3x de quase nada não é sinal
                 and now - datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00")) <= timedelta(days=7)]
        if not cands:
            return None
        v = max(cands, key=lambda v: int(v["statistics"].get("viewCount", 0)))
        seed = {"id": v["id"], "title": v["snippet"]["title"], "views": int(v["statistics"]["viewCount"]), "median": med,
                "mold": "", "script": v["snippet"].get("description", "")[:600]}
        key = _tokens(seed["title"])
        for f in sorted((HERE.parent / "roteirista" / "data" / "scripts").glob("*.json"), reverse=True)[:40]:   # roteiro do Short, se este repositório o tiver
            for sc in jload(f, {}).get("scripts", []):
                t = _tokens(sc.get("title", ""))
                if t and key and len(t & key) / len(t | key) >= 0.8:
                    seed.update(mold=sc.get("mold", ""), script=str(sc.get("full_voiceover", ""))[:1800])
        return seed
    except Exception as e:
        log("short vencedor: sem dados:", type(e).__name__)
        return None


def yt_upload(video: Path, title: str, description: str, tags: list[str], publish_at: datetime) -> str:
    body = {"snippet": {"title": title[:100], "description": description[:5000], "tags": tags, "categoryId": "27",
                        "defaultLanguage": "en-US", "defaultAudioLanguage": "en-US"},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False, "embeddable": True,
                       "publishAt": publish_at.strftime("%Y-%m-%dT%H:%M:%S.000Z")}}
    size = video.stat().st_size
    r = requests.post("https://www.googleapis.com/upload/youtube/v3/videos", timeout=60,
                      params={"uploadType": "resumable", "part": "snippet,status"}, data=json.dumps(body),
                      headers={**yt_headers(), "Content-Type": "application/json; charset=UTF-8",
                               "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    if r.status_code != 200:
        raise RuntimeError(f"início do upload: HTTP {r.status_code} {r.text[:300]}")
    session, offset, tries, chunk = r.headers["Location"], 0, 0, 16 * 1024 * 1024
    with video.open("rb") as f:
        while True:
            f.seek(offset); data = f.read(chunk)
            try:
                r = requests.put(session, data=data, timeout=600, headers={
                    **yt_headers(), "Content-Range": f"bytes {offset}-{offset + len(data) - 1}/{size}"})
            except requests.RequestException:
                r = None
            if r is not None and r.status_code in (200, 201):
                return r.json()["id"]
            if r is not None and r.status_code == 308:
                rng = r.headers.get("Range"); offset = int(rng.split("-")[1]) + 1 if rng else 0; tries = 0
                continue
            tries += 1
            if tries > 5 or (r is not None and r.status_code < 500 and r.status_code != 429):
                raise RuntimeError(f"upload: HTTP {getattr(r, 'status_code', 'rede')} {getattr(r, 'text', '')[:300]}")
            time.sleep(2 ** tries)
            q = requests.put(session, headers={**yt_headers(), "Content-Range": f"bytes */{size}"}, timeout=60)
            if q.status_code in (200, 201):
                return q.json()["id"]
            rng = q.headers.get("Range"); offset = int(rng.split("-")[1]) + 1 if rng else 0


def yt_playlist() -> str | None:
    """Playlist dos vídeos longos do canal (cria na primeira vez). Playlist e link na descrição seguram o espectador
    por mais vídeos (horas para o YPP). Token sem o escopo `youtube` (só upload): devolve None e segue sem playlist."""
    nome = CANAL.get("playlist") or f"{CANAL['nome']}: Full Episodes"
    try:
        r = requests.get(f"{API}/playlists", headers=yt_headers(), timeout=30,
                         params={"part": "snippet", "mine": "true", "maxResults": 50})
        if r.status_code != 200:
            log("playlist: sem permissão para listar", r.status_code); return None
        for it in r.json().get("items", []):
            if it["snippet"]["title"] == nome:
                return it["id"]
        r = requests.post(f"{API}/playlists", params={"part": "snippet,status"}, headers=yt_headers(), timeout=30, json={
            "snippet": {"title": nome, "description": f"Every full-length video from {CANAL['nome']}, newest first."},
            "status": {"privacyStatus": "public"}})
        if r.status_code != 200:
            log("playlist: não deu para criar", r.status_code); return None
        return r.json()["id"]
    except Exception as e:
        log("playlist:", type(e).__name__); return None


def yt_playlist_add(pl: str, video_id: str):
    r = requests.post(f"{API}/playlistItems", params={"part": "snippet"}, headers=yt_headers(), timeout=30, json={
        "snippet": {"playlistId": pl, "position": 0, "resourceId": {"kind": "youtube#video", "videoId": video_id}}})
    if r.status_code != 200:                     # posição 0 falha em playlist ordenada pelo YouTube: põe no fim
        r = requests.post(f"{API}/playlistItems", params={"part": "snippet"}, headers=yt_headers(), timeout=30, json={
            "snippet": {"playlistId": pl, "resourceId": {"kind": "youtube#video", "videoId": video_id}}})
    log("playlist:", "vídeo incluído" if r.status_code == 200 else f"falhou {r.status_code}")


def yt_comentar(video_id: str, texto: str) -> bool:
    """Comentário do próprio canal no vídeo (pergunta + links): puxa comentários e leva para o próximo vídeo.
    A API não fixa comentário; o do dono já aparece no topo para quem abre. Precisa do escopo youtube."""
    try:
        r = requests.post(f"{API}/commentThreads", params={"part": "snippet"}, headers=yt_headers(), timeout=30,
                          json={"snippet": {"videoId": video_id, "topLevelComment": {"snippet": {"textOriginal": texto[:9000]}}}})
        log("comentário:", "ok" if r.status_code == 200 else f"falhou {r.status_code} {r.text[:150]}")
        return r.status_code == 200
    except Exception as e:
        log("comentário:", type(e).__name__); return False


def texto_comentario(seo: dict, prev: dict | None, pl: str | None) -> str:
    perg = seo.get("pergunta") or "Be honest: what would you have done in this situation? Tell me below."
    t = perg
    if prev:
        t += f"\n\nWatch next: {prev['title']} https://youtu.be/{prev['video_id']}"
    if pl:
        t += f"\n\nEvery full episode: https://www.youtube.com/playlist?list={pl}"
    return t


def yt_thumbnail(video_id: str, jpg: Path):
    r = requests.post("https://www.googleapis.com/upload/youtube/v3/thumbnails/set", params={"videoId": video_id},
                      headers={**yt_headers(), "Content-Type": "image/jpeg"}, data=jpg.read_bytes(), timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"capa: HTTP {r.status_code} {r.text[:200]}")


# ---------------------------------------------------------------- tema + roteiro
def _tokens(s: str) -> set[str]:
    stop = set("the a an of to and in on for how why what who with his her their my your is was this that from "
               "by at it its he she they one into after before story".split())
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in stop and len(w) > 2}


def too_similar(title: str, olds: list[str]) -> str | None:
    t = _tokens(title)
    for o in olds:
        u = _tokens(o)
        if t and u and len(t & u) / len(t | u) >= 0.5:
            return o
    return None


def history() -> list[dict]:
    return jload(DATA / "historico.json", [])


def step_roteiro(day: str, d: Path, teste: bool) -> dict:
    out = d / "roteiro.json"
    if out.exists():
        old = jload(out)
        w = sum(len(b.get("say", "").split()) for c in old.get("chapters", []) for b in c.get("beats", []))
        if teste or WORDS_MIN * 0.93 <= w <= WORDS_MAX * 1.10:
            return old
        log(f"roteiro guardado com {w} palavras (ensaio antigo ou fora da faixa): refazendo")
        out.unlink()
    hist = history()
    olds = [h["title"] for h in hist] + channel_titles()
    n_ch = 2 if teste else 7
    seed = None if teste else short_vencedor(hist)
    seed_txt = ""
    if seed:
        log(f"semente: Short {seed['id']} '{seed['title']}' com {seed['views']} views (mediana {seed['median']:.0f})")
        olds = [o for o in olds if not too_similar(seed["title"], [o])]
        seed_txt = f"""THIS video grows from the channel's best recent Short, which viewers already proved they want.
Short title: "{seed['title']}"{' (format: ' + seed['mold'] + ')' if seed['mold'] else ''}
Short narration: {seed['script']}
Keep the SAME question or claim in the long title (same key words), the same protagonist and situation, and the same
structure stretched out: more time jumps, more reversals, deeper consequences. The cold open starts by saying the
title sentence itself. Do not just repeat the Short: it becomes the first act."""
    feedback = ""
    for attempt in range(3):
        outline = ask_json(STYLE, RET.LONG_OUTLINE + "\n\n" + f"""Plan ONE long-form video (8 to 10 minutes) for {day}.
It must earn watch time: one complete story with a real problem, rising stakes, a turning point and a payoff,
teaching ONE core idea of the channel in depth (not a list of tips, not a stretched short).
Structure: a cold-open hook (the most dramatic moment or number, then "let's go back"), then {n_ch} chapters.
Every chapter ends with an open loop that makes the viewer need the next one. The last chapter delivers the
payoff and a clear takeaway. Long-form topics already used on this channel (never repeat or come close):
{json.dumps([h.get('topic') or h['title'] for h in hist][-60:])}
Recent titles on the channel, including shorts (avoid the same story or angle):
{json.dumps(olds[:120])}
{seed_txt}
{feedback}
Answer JSON: {{"topic": "the core idea in 6-10 words", "title": "YouTube title, max 65 chars, curiosity + clear
benefit, no clickbait lies, no ALL CAPS words", "premise": "3 sentences", "characters": [{{"name": "...",
"look": "one visual trait that makes this stick figure recognisable, e.g. red scarf, round glasses"}}]
(1 to 3 characters, the first is the protagonist), "numbers": "a month-by-month or step-by-step ledger of every figure the story will mention, with running balances, so that all of it adds up exactly",
"hook": "what the cold open shows and says", "chapters": [{{"title": "max 5 words", "goal": "what happens and
what the viewer learns", "open_loop": "the question left hanging"}}]}}""", temperature=1.0)
        clash = too_similar(outline.get("title", ""), olds) or too_similar(outline.get("topic", ""), [h.get("topic", "") for h in hist])
        if clash:
            feedback = f'Your previous idea "{outline.get("title")}" is too close to "{clash}". Pick a clearly different subject.'
            continue
        if len(outline.get("chapters", [])) != n_ch:
            feedback = f"Give exactly {n_ch} chapters."
            continue
        break
    else:
        raise RuntimeError("não saiu um tema novo em 3 tentativas: " + feedback)

    per = (WORDS_MIN + WORDS_MAX) // 2 // 7
    beats_rule = f"""Write the narration as BEATS. One beat = one still illustration on screen for 6 to 9 seconds:
"say" = 16 to 26 spoken words (complete sentences, natural spoken English, contractions, numbers written the way
they are spoken is not needed: write $4,200 and 12%); "scene" = what the still illustration shows, concrete and
drawable: who (by name), doing what, where, with which object and facial expression, max 30 words, no text in
the picture; "label" = optional short on-screen figure or phrase (max 4 words, e.g. "$4,200 debt"), only when a
number or key term is spoken, else "". Vary places and actions: never two beats in a row with the same scene.
{RET.LONG_BEATS}
Each chapter has {int(per * 1.12)} to {int(per * 1.25)} words (10 to 12 beats); count them, shorter chapters are rejected."""
    chapters, prev = [], ""
    groups = [[-1, 0, 1, 2], [3, 4], [5, 6]] if not teste else [[-1, 0, 1]]
    for g in groups:
        want = [("HOOK (cold open, 3 to 4 beats, about 70 words, ends with a line that starts the story)" if i < 0
                 else f'Chapter {i + 1}: {json.dumps(outline["chapters"][i])}') for i in g]
        fb = ""
        for attempt in range(3):
            part = ask_json(STYLE, f"""Outline of the video:\n{json.dumps({k: outline[k] for k in ('title', 'premise', 'characters', 'numbers', 'hook')})}
All chapters: {json.dumps([c['title'] for c in outline['chapters']])}
Story so far (last lines already written): {prev[-900:] or '(nothing yet)'}

Write now, in order, ONLY these parts:\n""" + "\n".join(want) + f"""\n\n{beats_rule}
Keep continuity with the story so far, do not recap it. {'The last chapter ends with the takeaway in one memorable sentence and a short invitation to subscribe for a new story every day.' if 6 in g or teste else 'Do not conclude the story yet.'}
{fb}
Answer JSON: {{"parts": [{{"title": "HOOK or the chapter title", "beats": [{{"say": "...", "scene": "...", "label": ""}}]}}]}}""", temperature=0.9)
            parts = part.get("parts", [])
            for p in parts:                              # beat vazio some; frase curtinha ("Let's go back.") junta no beat anterior
                merged = []
                for b in p.get("beats", []):
                    say = str(b.get("say", "")).strip()
                    if not say:
                        continue
                    if len(say.split()) < 8 and merged and len(merged[-1]["say"].split()) + len(say.split()) <= 36:
                        merged[-1]["say"] += " " + say
                    else:
                        merged.append({**b, "say": say})
                p["beats"] = merged
            problems = []
            if len(parts) != len(g):
                problems.append(f"expected {len(g)} parts, got {len(parts)}")
            for p, i in zip(parts, g):
                wc = sum(len(b.get("say", "").split()) for b in p.get("beats", []))
                lo, hi = (35, 120) if i < 0 else (per * 0.58, per * 1.4)
                if not lo <= wc <= hi:
                    problems.append(f'part "{p.get("title")}" has {wc} words, needs {int(lo)} to {int(hi)}')
                for b in p.get("beats", []):
                    n = len(b.get("say", "").split())
                    if n < 5 or n > 38 or not b.get("scene"):
                        problems.append(f'beat "{b.get("say", "")[:40]}" has {n} words or no scene (16 to 26 words each)')
                    low = b.get("say", "").lower()
                    problems += [f'forbidden phrase "{x}"' for x in BANNED if x in low]
            if not problems:
                break
            fb = "Fix these problems from your previous answer: " + "; ".join(problems[:8])
        else:
            raise RuntimeError("roteiro reprovado 3x: " + "; ".join(problems[:6]))
        for p, i in zip(parts, g):
            chapters.append({"title": "Intro" if i < 0 else outline["chapters"][i]["title"], "beats": p["beats"]})
            prev += " " + " ".join(b["say"] for b in p["beats"])
    # passe de retenção: reescreve só as falas repetidas, paradas ou fora do tema (se o Gemini falhar, segue sem)
    try:
        numbered = [f"{ci}.{bi} {b['say']}" for ci, c in enumerate(chapters) for bi, b in enumerate(c["beats"])]
        ed = ask_json(RET.LONG_EDIT, f"Premise: {outline.get('premise')}\nPlanned figures: {outline.get('numbers')}\n"
                      "Lines (chapter.beat text):\n" + "\n".join(numbered), temperature=0.4)
        done = 0
        for f in (ed.get("fixes") or [])[:12]:
            try:
                ci, bi = (int(x) for x in str(f["id"]).split("."))
                say = str(f["say"]).strip()
                if 12 <= len(say.split()) <= 38 and not any(x in say.lower() for x in BANNED):
                    chapters[ci]["beats"][bi]["say"] = say
                    done += 1
            except (KeyError, ValueError, IndexError, TypeError):
                pass
        log(f"passe de retenção: {done} falas reescritas")
    except (LLMError, AttributeError) as e:
        log(f"passe de retenção pulado: {e}")
    # revisão das contas e da coerência antes de gastar narração e imagens (corrige só os beats errados)
    for _ in range(2):
        numbered = [f"{ci}.{bi} {b['say']}" for ci, c in enumerate(chapters) for bi, b in enumerate(c["beats"])]
        rev = ask_json("You are a meticulous fact, logic and math checker for a YouTube channel.", f"""Check this narration line by line.
Planned figures: {outline.get('numbers')}\nLines (chapter.beat text):\n""" + "\n".join(numbered) + """\n
First rebuild the money ledger yourself: starting amount, every income and cost in order, running balance after each line that mentions a figure. Then find ONLY real errors: a balance or total that your ledger does not reproduce, costs that exceed the money available without the story saying where it came from, arithmetic that does not add up, figures that contradict an earlier line, a character or
fact that changes without explanation, a forbidden promise of returns. For each, rewrite the line so the story
stays the same but is correct (same length, 16 to 26 words).
Answer JSON: {"fixes": [{"id": "chapter.beat", "problem": "...", "say": "corrected line"}]} (empty list if all good)""", temperature=0.2)
        fixes = rev.get("fixes", [])
        for f in fixes:
            try:
                ci, bi = (int(x) for x in str(f["id"]).split("."))
                if 8 <= len(f["say"].split()) <= 38 and not any(x in f["say"].lower() for x in BANNED):
                    chapters[ci]["beats"][bi]["say"] = f["say"].strip()
            except (KeyError, ValueError, IndexError):
                pass
        log(f"revisão do roteiro: {len(fixes)} correções")
        if not fixes:
            break
    prev = " ".join(b["say"] for c in chapters for b in c["beats"])
    words = len(prev.split())
    if not teste and not WORDS_MIN * 0.93 <= words <= WORDS_MAX * 1.10:
        raise RuntimeError(f"roteiro com {words} palavras, fora de {WORDS_MIN}-{WORDS_MAX}")
    script = {"date": day, **{k: outline.get(k) for k in ("topic", "title", "premise", "characters", "numbers")},
              "words": words, "chapters": chapters}
    if seed:
        script["origem_short"] = {k: seed[k] for k in ("id", "title", "views", "median", "mold")}
    jsave(out, script)
    log(f"roteiro: {outline['title']!r}, {words} palavras, {sum(len(c['beats']) for c in chapters)} beats")
    return script


# ---------------------------------------------------------------- narração
def flat_beats(script: dict) -> list[dict]:
    out = []
    for ci, c in enumerate(script["chapters"]):
        for bi, b in enumerate(c["beats"]):
            out.append({**b, "chapter": ci, "first": bi == 0, "last": bi == len(c["beats"]) - 1})
    return out


def step_narracao(script: dict, m: Path) -> dict:
    wav, meta = m / "voz.wav", m / "voz.json"
    if wav.exists() and meta.exists():
        return jload(meta)
    beats = flat_beats(script)
    segs = [{"text": b["say"], "speed": CANAL.get("velocidade", 1.0), "pause_after": 0.75 if b["last"] else 0.28} for b in beats]
    py = os.environ.get("KOKORO_PYTHON", "")
    if py and Path(py).exists():
        cfg = m / "voz.cfg.json"
        jsave(cfg, {"voice": CANAL.get("voz", "am_michael"), "out_wav": str(wav), "out_json": str(meta), "segments": segs})
        t = time.time()
        sh([py, str(HERE / "kokoro_tts.py"), str(cfg)])
        log(f"narração Kokoro em {time.time() - t:.0f}s")
        return jload(meta)
    if os.environ.get("NARRADOR") != "falso":
        raise RuntimeError("Kokoro não instalado (KOKORO_PYTHON); use NARRADOR=falso só para testar a montagem")
    import numpy as np                                   # teste local sem voz: silêncio com os tempos estimados
    t0, out, chars, st, en = 0.15, [], [], [], []
    for i, s in enumerate(segs):
        dur = len(s["text"].split()) / 2.75
        for k, ch in enumerate(s["text"] + " "):
            chars.append(ch); st.append(round(t0 + dur * k / (len(s["text"]) + 1), 3)); en.append(round(t0 + dur * (k + 1) / (len(s["text"]) + 1), 3))
        out.append({"index": i, "start": round(t0, 3), "end": round(t0 + dur, 3)}); t0 += dur + s["pause_after"]
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
        w.writeframes((np.random.randn(int(t0 * 24000)) * 30).astype("int16").tobytes())
    al = {"characters": chars, "character_start_times_seconds": st, "character_end_times_seconds": en}
    jsave(meta, {"alignment": al, "segments": out, "engine": "falso"})
    return jload(meta)


# ---------------------------------------------------------------- legendas + montagem
def _ts(t: float) -> str:
    t = max(0.0, t); h = int(t // 3600); mi = int(t % 3600 // 60); s = t % 60
    return f"{h}:{mi:02d}:{s:05.2f}"


def build_ass(script: dict, voz: dict, path: Path, total: float):
    al = voz["alignment"]
    words, cur, s0 = [], "", None
    for ch, a, b in zip(al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]):
        if ch.isspace():
            if cur:
                words.append((cur, s0, b)); cur, s0 = "", None
        else:
            if s0 is None:
                s0 = a
            cur += ch; e = b
    if cur:
        words.append((cur, s0, e))
    lines, grp = [], []
    for w in words:                                      # frases curtas de até 5 palavras / 30 letras, quebrando na pontuação
        gap = grp and w[1] - grp[-1][2] > 0.45
        if grp and (gap or len(grp) >= 5 or len(" ".join(x[0] for x in grp)) + len(w[0]) > 30 or grp[-1][0][-1] in ".?!"):
            lines.append(grp); grp = []
        grp.append(w)
    if grp:
        lines.append(grp)
    font = "Montserrat ExtraBold"
    ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{rodizio.ass_styles(_ESTILO['v'])}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    esc = lambda s: s.replace("{", "(").replace("}", ")").replace("\n", " ")
    for i, g in enumerate(lines):
        end = min(g[-1][2] + 0.25, lines[i + 1][0][1]) if i + 1 < len(lines) else g[-1][2] + 0.3
        ass += f"Dialogue: 2,{_ts(g[0][1])},{_ts(end)},Cap,,0,0,0,,{esc(' '.join(x[0] for x in g))}\n"
    beats = flat_beats(script)
    n = 0
    for b, seg in zip(beats, voz["segments"]):
        if b["first"] and b["chapter"] > 0:
            n += 1
            ass += (f"Dialogue: 1,{_ts(seg['start'])},{_ts(seg['start'] + 4.0)},Chap,,0,0,0,,"
                    f"{{\\fad(300,400)}}{n}. {esc(script['chapters'][b['chapter']]['title']).upper()}\n")
        if b.get("label") and not getattr(visual, "DRAWS_LABELS", False):
            ass += (f"Dialogue: 1,{_ts(seg['start'] + 0.4)},{_ts(seg['end'])},Lab,,0,0,0,,"
                    f"{{\\fad(200,200)}}{esc(b['label'])}\n")
    path.write_text(ass)


_CTX: dict = {}
MOVES = ["in", "left", "out", "right", "in_tl", "out_br"]


def _clip(i: int, still: Path, t0: float, dur: float, ass: Path, out: Path, preset: str, seq=None):
    n = max(2, round(dur * FPS)); mv = MOVES[i % len(MOVES)]
    if seq:                                              # movimento.py: vários desenhos na mesma tomada, a câmera segue igual
        try:
            return _clip_seq(i, seq, t0, n, mv, ass, out, preset)
        except Exception as e:  # noqa: BLE001 - se falhar, a tomada sai com a imagem única
            log(f"movimento: beat {i} sem movimento ({type(e).__name__}: {str(e)[:80]})")
    Z = 0.10                                             # zoom lento: 10% ao longo do beat
    z = {"in": f"1+{Z}*on/{n}", "out": f"{1 + Z}-{Z}*on/{n}", "in_tl": f"1+{Z}*on/{n}", "out_br": f"{1 + Z}-{Z}*on/{n}"}.get(mv, f"{1 + Z}")
    cx, cy = "(iw-iw/zoom)/2", "(ih-ih/zoom)/2"
    x = {"left": f"(iw-iw/zoom)*(1-on/{n})", "right": f"(iw-iw/zoom)*on/{n}", "in_tl": f"(iw-iw/zoom)*0.3", "out_br": f"(iw-iw/zoom)*0.7"}.get(mv, cx)
    y = {"in_tl": f"(ih-ih/zoom)*0.35", "out_br": f"(ih-ih/zoom)*0.65"}.get(mv, cy)
    fade = f",fade=t=in:st=0:d=0.18" if i else ""
    vf = (f"scale={W * 2}:{H * 2}:flags=bicubic,zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={W}x{H}:fps={FPS}{fade},"
          f"setpts=PTS+{t0:.3f}/TB,subtitles='{ass}':fontsdir='{HERE / 'fonts'}',setpts=PTS-STARTPTS,format=yuv420p")
    sh(["ffmpeg", "-y", "-v", "error", "-i", str(still), "-vf", vf, "-frames:v", str(n), "-r", str(FPS),
        "-c:v", "libx264", "-preset", preset, "-crf", "19", "-g", str(FPS * 2), "-an", str(out)])


def _zoom(mv: str, n: int):
    Z = 0.10
    z = {"in": f"1+{Z}*on/{n}", "out": f"{1 + Z}-{Z}*on/{n}", "in_tl": f"1+{Z}*on/{n}", "out_br": f"{1 + Z}-{Z}*on/{n}"}.get(mv, f"{1 + Z}")
    cx, cy = "(iw-iw/zoom)/2", "(ih-ih/zoom)/2"
    x = {"left": f"(iw-iw/zoom)*(1-on/{n})", "right": f"(iw-iw/zoom)*on/{n}", "in_tl": f"(iw-iw/zoom)*0.3", "out_br": f"(iw-iw/zoom)*0.7"}.get(mv, cx)
    y = {"in_tl": f"(ih-ih/zoom)*0.35", "out_br": f"(ih-ih/zoom)*0.65"}.get(mv, cy)
    return z, x, y


def _clip_seq(i: int, seq: list, t0: float, n: int, mv: str, ass: Path, out: Path, preset: str):
    """Como _clip, mas a entrada é uma lista [(jpg, segundos)]: a imagem troca dentro da tomada e o zoom é contínuo."""
    lista = out.with_suffix(".txt")
    linhas = []
    for f, seg in seq:
        linhas += [f"file '{Path(f).resolve()}'", f"duration {max(seg, 1.0 / FPS):.4f}"]
    linhas.append(f"file '{Path(seq[-1][0]).resolve()}'")
    lista.write_text("\n".join(linhas) + "\n")
    z, x, y = _zoom(mv, n)
    fade = f",fade=t=in:st=0:d=0.18" if i else ""
    vf = (f"fps={FPS},scale={W * 2}:{H * 2}:flags=bicubic,zoompan=z='{z}':x='{x}':y='{y}':d=1:s={W}x{H}:fps={FPS}{fade},"
          f"setpts=PTS+{t0:.3f}/TB,subtitles='{ass}':fontsdir='{HERE / 'fonts'}',setpts=PTS-STARTPTS,format=yuv420p")
    sh(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lista), "-vf", vf, "-frames:v", str(n),
        "-r", str(FPS), "-c:v", "libx264", "-preset", preset, "-crf", "19", "-g", str(FPS * 2), "-an", str(out)])
    if not out.exists() or out.stat().st_size < 2000:
        raise RuntimeError("clipe vazio")


def _movimento(beats: list, script: dict, ctx: dict, stills: Path, starts: list, ends: list) -> dict:
    """Sequência de desenhos de cada beat (movimento.py). {} = tudo parado, como antes. Guarda em stills/NNN.mov.json."""
    out = {}
    try:
        sys.path.insert(0, str(HERE.parent / "criador-de-videos")); sys.path.insert(0, str(HERE))
        import movimento
        if not movimento.ligado():
            return {}
        movimento.FPS_ANIM = float(os.environ.get("MOVIMENTO_FPS_LONGO", "4"))
        movimento.MAX_S = float(os.environ.get("MOVIMENTO_MAX_S_LONGO", "900"))
        movimento.novo_video()
        chave = next((k for k in ("traco_plan", "quadro_plan") if isinstance(ctx.get(k), list)), None)
        plan = ctx.get(chave) if chave else None
        t = time.time()
        ordem = list(range(0, len(beats), 2)) + list(range(1, len(beats), 2))   # se o teto de tempo acabar, fica um sim, um não
        for i in ordem:
            reg = stills / f"{i:03d}.mov.json"
            if reg.exists():
                try:
                    seq = [(f, d) for f, d in json.loads(reg.read_text())]
                    if seq and all(Path(f).exists() for f, _ in seq):
                        out[i] = seq
                    continue
                except Exception:  # noqa: BLE001
                    pass
            if not plan or i >= len(plan) or not isinstance(plan[i], dict):
                continue
            orig, b = plan[i], beats[i]
            pedido = {**b, "index": i, "chapter_title": script["chapters"][b["chapter"]]["title"]}

            def desenhar(q, f, i=i, pedido=pedido):
                plan[i] = q
                try:
                    visual.render_still(pedido, ctx, Path(f))
                finally:
                    plan[i] = orig
            seq = movimento.sequencia(desenhar, orig, ends[i] - starts[i], str(stills / f"{i:03d}"), log)
            reg.write_text(json.dumps(seq or []))
            if seq:
                out[i] = seq
        log(f"movimento: {len(out)}/{len(beats)} beats ({time.time() - t:.0f}s)")
    except Exception as e:  # noqa: BLE001
        log(f"movimento desligado nesta rodada ({type(e).__name__}: {str(e)[:80]})")
    return out


def step_montagem(script: dict, voz: dict, m: Path) -> Path:
    final = m / "video.mp4"
    if final.exists():
        return final
    beats = flat_beats(script); segs = voz["segments"]
    total = segs[-1]["end"] + 1.2
    starts = [0.0] + [s["start"] - 0.12 for s in segs[1:]]
    ends = starts[1:] + [total]
    _ESTILO["v"] = rodizio.estilo_do_video(m.name, DATA / m.name, m)
    rodizio.estilos.usar(_ESTILO["v"]); log(f"estilo visual do dia {m.name}: {_ESTILO['v']}")
    stills = m / "stills"; stills.mkdir(exist_ok=True)
    t = time.time()
    ctx = {"script": script, "dir": stills, "size": (W, H), "log": log}
    _CTX.update(ctx)
    if any(not (stills / f"{i:03d}.jpg").exists() for i in range(len(beats))):
        visual.prepare(ctx); _CTX.update(ctx)
    for i, b in enumerate(beats):
        p = stills / f"{i:03d}.jpg"
        if not p.exists():
            visual.render_still({**b, "index": i, "chapter_title": script["chapters"][b["chapter"]]["title"]}, ctx, p)
    mov = _movimento(beats, script, _CTX, stills, starts, ends)
    rodizio.estilos.usar("traco")
    log(f"imagens ({visual.NAME}, {_ESTILO['v']}): {len(beats)} em {time.time() - t:.0f}s")
    ass = m / "legendas.ass"; build_ass(script, voz, ass, total)
    clips = m / "clips"; clips.mkdir(exist_ok=True)
    preset = os.environ.get("LONGO_PRESET", "veryfast")
    t = time.time()
    with ThreadPoolExecutor(max_workers=int(os.environ.get("LONGO_WORKERS", os.cpu_count() or 2))) as ex:
        list(ex.map(lambda i: (clips / f"{i:03d}.mp4").exists() or _clip(
            i, stills / f"{i:03d}.jpg", starts[i], ends[i] - starts[i], ass, clips / f"{i:03d}.mp4", preset, mov.get(i)), range(len(beats))))
    (m / "lista.txt").write_text("".join(f"file 'clips/{i:03d}.mp4'\n" for i in range(len(beats))))
    log(f"clipes em {time.time() - t:.0f}s")
    # trilha própria (sintetizada, sem direitos de terceiros), baixinha, trocando de faixa a cada ~100 s
    import numpy as np, gen_music
    seed = int(hashlib.sha1(script["date"].encode()).hexdigest(), 16) % 1000
    bed = m / "trilha.wav"
    if not bed.exists():
        tr = [gen_music.track(seed + k, 100) for k in range(3)]
        full = np.concatenate([tr[k % 3] for k in range(int(total // 100) + 1)])[: int(total * gen_music.SR)]
        fade = 3 * gen_music.SR; full[-fade:] *= np.linspace(1, 0, fade)[:, None]
        with wave.open(str(bed), "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(gen_music.SR)
            w.writeframes((full * 32767).astype(np.int16).tobytes())
    sh(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "lista.txt", "-i", "voz.wav", "-i", "trilha.wav",
        "-filter_complex", "[1:a]aresample=48000,highpass=f=70,acompressor=threshold=-18dB:ratio=3:attack=5:release=120,volume=1.6[v];"
                           "[2:a]volume=0.055[b];[v][b]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,apad[a]",
        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest",
        "-movflags", "+faststart", "video.mp4"], cwd=m)
    log(f"montagem pronta: {total:.0f}s")
    return final


# ---------------------------------------------------------------- SEO + capa
def chapters_list(script: dict, voz: dict) -> list[tuple[int, str]]:
    out, beats = [], flat_beats(script)
    for b, s in zip(beats, voz["segments"]):
        if b["first"]:
            out.append((0 if not out else int(s["start"]), script["chapters"][b["chapter"]]["title"]))
    return out


def step_seo(script: dict, voz: dict, d: Path, evitar: list[str] | None = None) -> dict:
    out = d / "seo.json"
    if out.exists():
        return jload(out)
    evitar = [e for e in (evitar or []) if e]
    seed_rule = ""
    if script.get("origem_short"):
        seed_rule = (f"\nThis video extends the Short \"{script['origem_short']['title']}\": the title and the thumbnail text must "
                     "keep that same question or claim (same key words), so viewers of the Short recognise it.")
    if evitar:                                   # repostagem: tudo novo, nada parecido com o que já foi ao ar
        seed_rule += ("\nThis video is being re-released with completely NEW packaging. The title must use different words "
                      f"and a different angle from these old titles: {evitar}. The thumb_text must also be new.")
    seo = ask_json(STYLE, f"""Write the YouTube metadata for this long-form video.
Title idea: {script['title']}{seed_rule}\nPremise: {script['premise']}\nChapters: {[c['title'] for c in script['chapters']]}
Answer JSON: {{"title": "max 65 characters, curiosity + clear benefit, truthful, at most one capitalised word",
"description": "2 short paragraphs: first sentence repeats the promise with the main keyword, then what the viewer
will learn. No hashtags, no links, no timestamps.", "tags": ["12 to 18 search phrases people type, lower case"],
"hashtags": ["3 hashtags without #"], "thumb_text": "2 to 4 SHORT words (max 18 characters), huge-font hook: a dollar amount or number plus a shock word,
or a blunt tension, different words from the title", "thumb_beat": "the 'say' text of the single most visual, dramatic moment (copy its first 6 words)",
"pergunta": "one short question to the viewer about a choice in this story that makes them want to answer in the comments",
{capa_split.PROMPT_SPLIT}}}
Characters: {[c.get('name') for c in script.get('characters', [])]}
Numbers in the story: {script.get('numbers', '')}""", temperature=0.7)
    title = seo.get("title", script["title"]).strip()
    if title == title.lower():                 # o Gemini às vezes devolve tudo em minúsculas
        small = {"a", "an", "the", "and", "or", "but", "of", "to", "in", "on", "at", "for", "with", "by", "from", "as"}
        ws = title.split()
        title = " ".join(w if (i and w in small) else w[:1].upper() + w[1:] for i, w in enumerate(ws))
    if evitar:
        if len(title) > 70 or title.lower() in {e.lower() for e in evitar}:
            title = (seo.get("thumb_text", "").title() + ": " + script["title"])[:70]
    elif len(title) > 70 or too_similar(title, [h["title"] for h in history()]):
        title = script["title"][:70]
    ch = chapters_list(script, voz)
    stamp = lambda s: f"{s // 60}:{s % 60:02d}"
    desc = (seo.get("description", script["premise"]).strip() + "\n\nChapters\n" + "\n".join(f"{stamp(s)} {t}" for s, t in ch)
            + "\n\n" + CANAL["chamada"] + "\n\n"
            + CANAL["aviso"] + "\n\n"
            + " ".join("#" + re.sub(r"\W", "", h) for h in seo.get("hashtags", [])[:3]))
    tags, n = [], 0
    for t in seo.get("tags", []):
        t = str(t).strip().lower()
        if t and n + len(t) + 1 <= 450:
            tags.append(t); n += len(t) + 1
    res = {"title": title, "description": desc, "tags": tags, "thumb_text": _cut(str(seo.get("thumb_text", "")), 28),
           "thumb_beat": seo.get("thumb_beat", ""), "chapters": ch,
           "pergunta": str(seo.get("pergunta", ""))[:300],
           "thumb_split": seo.get("thumb_split") if isinstance(seo.get("thumb_split"), dict) else None}
    jsave(out, res)
    return res


def _thumb_idx(script: dict, seo: dict) -> int:
    beats = flat_beats(script)
    key = " ".join(seo.get("thumb_beat", "").lower().split()[:5])
    return next((i for i, b in enumerate(beats) if key and key in b["say"].lower()), 0)


def _texto_roteiro(script: dict) -> str:
    return " ".join(b["say"] for b in flat_beats(script)).lower()


def _conceito(script: dict, seo: dict, d: Path | None = None) -> dict:
    """Conceito da capa (objeto concreto da história, o que está escrito nele, emoção). Vem do SEO; vídeo antigo sem
    conceito pede ao Gemini uma vez (guarda no seo.json); sem Gemini, regras. Número que não está no roteiro sai."""
    c = seo.get("thumb_concept") if isinstance(seo.get("thumb_concept"), dict) else None
    if not c:
        try:
            got = ask_json(STYLE, f"""Design the YouTube thumbnail concept for this story.
Title: {seo.get('title') or script.get('title')}\nThumbnail text (already decided): {seo.get('thumb_text', '')}
Premise: {script.get('premise', '')}\nCharacters: {[x.get('name') for x in script.get('characters', [])]}
Numbers: {script.get('numbers', '')}
Answer JSON: {{{capa_historia.PROMPT_CONCEITO}}}""", temperature=0.6)
            c = got.get("thumb_concept", got) if isinstance(got, dict) else None
        except Exception as e:  # noqa: BLE001
            log("capa: conceito pelo Gemini falhou, usando regras:", type(e).__name__, e)
        if c and d is not None and seo:
            seo["thumb_concept"] = c
            jsave(d / "seo.json", seo)
    c = dict(c or capa_historia.conceito_por_regras(script, seo))
    txt = _texto_roteiro(script) + " " + json.dumps(script.get("numbers", "")).lower()
    for k in ("object_text", "object_sub"):          # nunca mostrar na capa um número que o vídeo não diz
        v = str(c.get(k) or "")
        digs = re.sub(r"[^0-9]", "", v)
        if digs and digs not in re.sub(r"[^0-9]", "", txt):
            c[k] = ""
    return c


def _qa_capa(capa: Path, script: dict, seo: dict, conc: dict) -> tuple[bool, str]:
    """QA da capa: legível no celular, nada cortado, objeto e texto batem com a história. Sem Gemini: aprova."""
    try:
        v = ask_json("You are the strict thumbnail reviewer of a YouTube channel. You only reject real defects.",
                     f"""Video title: {seo.get('title') or script.get('title')}\nPremise: {script.get('premise', '')}
The image is the thumbnail. Judge it as it appears on a phone (small). Reject ONLY for: text cut off, overlapping or
unreadable; the big object or what is written on it does not belong to this story or contradicts the title; a
broken or garbled drawing (limbs through the face, pieces cut in half, empty white boxes); anything misleading.
Answer JSON: {{"approve": true/false, "reason": "one short sentence"}}""", images=[str(capa)], temperature=0.1)
        return bool(v.get("approve", True)), str(v.get("reason", ""))[:160]
    except Exception as e:  # noqa: BLE001
        return True, f"QA indisponível ({type(e).__name__})"


def _conceito_split(script: dict, seo: dict, d: Path | None = None) -> dict:
    """Conceito antes/depois (o problema na mão do protagonista / o resultado e os dois números). Vem do SEO; vídeo
    antigo pede ao Gemini uma vez e guarda no seo.json. Número que o roteiro não diz sai da capa."""
    c = seo.get("thumb_split") if isinstance(seo.get("thumb_split"), dict) else None
    if not c:
        got = ask_json(STYLE, f"""Design a BEFORE / AFTER split YouTube thumbnail for this story: left = the worst moment,
right = how it ends after the fix. Title: {seo.get('title') or script.get('title')}\nPremise: {script.get('premise', '')}
Characters: {[x.get('name') for x in script.get('characters', [])]}\nNumbers: {script.get('numbers', '')}
Answer JSON: {{{capa_split.PROMPT_SPLIT}}}""", temperature=0.6)
        c = got.get("thumb_split", got) if isinstance(got, dict) else None
        if not isinstance(c, dict) or not c.get("before"):
            raise RuntimeError("conceito antes/depois vazio")
        if d is not None and seo:
            seo["thumb_split"] = c
            jsave(d / "seo.json", seo)
    c = json.loads(json.dumps(c))
    dig = re.sub(r"[^0-9]", "", _texto_roteiro(script) + json.dumps(script.get("numbers", "")))
    for lado in ("before", "after"):
        for k in ("number", "object_text"):
            v = str((c.get(lado) or {}).get(k) or "")
            n = re.sub(r"[^0-9]", "", v)
            if n and n not in dig:                   # nunca mostrar um número que o vídeo não diz
                c.setdefault(lado, {})[k] = ""
    return c


def _capa_historia(script: dict, seo: dict, out: Path, d: Path | None = None) -> dict:
    """Capa antes/depois (capa_split.py) no estilo da referência aprovada pelo dono em 2026-12-06."""
    from traco.auto import looks_from_cast
    conc = _conceito_split(script, seo, d)
    cast = looks_from_cast(script.get("characters"))
    var = int(hashlib.md5(str(script.get("title", "")).encode()).hexdigest(), 16) % 97
    for tentativa in range(2):                     # QA da capa (Gemini vendo a imagem); reprovada: outra variação
        got = capa_split.compor(conc, cast, out, HERE / "fonts", var + tentativa)
        ok, motivo = _qa_capa(out, script, seo, conc)
        log(f"capa {got['layout']} {got['objeto']}: {'aprovada' if ok else 'reprovada: ' + motivo}")
        if ok:
            break
    return {"chave": "h1:" + rodizio.desenho_capa()["chave"], "layout": "historia-split", "estilo": "historia",
            "objeto": got["objeto"]}


def _capa(script: dict, seo: dict, stills: Path, out: Path, ctx: dict) -> dict:
    """Capa específica da história (capa_historia.py); se falhar, a capa CTR antiga / layout do rodízio."""
    try:
        if json.loads((HERE / "modo.json").read_text()).get("capa_historia", False):   # desligada até o dono aprovar as amostras (2026-12-06)
            return _capa_historia(script, seo, out, ctx.get("data_dir"))
    except Exception as e:  # noqa: BLE001
        log("capa da história falhou, usando a capa CTR:", type(e).__name__, e)
    beats = flat_beats(script)
    idx = _thumb_idx(script, seo)
    des = rodizio.desenho_capa()
    src = stills / f"{idx:03d}.jpg"
    if hasattr(visual, "render_thumb"):                 # o motor desenha uma base própria para a capa (sem rótulo)
        base = out.with_name("capa_base.jpg")
        try:
            rodizio.estilos.usar(des["estilo"])
            visual.render_thumb({**beats[idx], "index": idx}, {**ctx, "script": script, "size": (1280, 720)}, base)
            src = base
        except Exception as e:
            log("capa: base do motor falhou, usando a imagem do beat:", type(e).__name__, e)
        finally:
            rodizio.estilos.usar("traco")
    import capa_ctr                                   # formato de clique: close enorme + painel de cor + 2-4 palavras gigantes
    var, fonte = rodizio.variante_ctr(len(capa_ctr.CORES))   # cor e fonte mudam a cada bloco de 3 dias
    try:
        capa_ctr.compor(src, seo.get("thumb_text", ""), out, fonte, var)
        des = {**des, "layout": f"ctr{var}"}
    except Exception as e:
        log("capa ctr falhou, usando o layout do rodízio:", type(e).__name__, e)
        rodizio.compor_capa(src, seo.get("thumb_text", ""), des, out)
    return des


def step_capa(script: dict, seo: dict, m: Path) -> Path:
    out = m / "capa.jpg"
    if out.exists():
        return out
    des = _capa(script, seo, m / "stills", out, {**_CTX, "script": script, "dir": m / "stills", "data_dir": DATA / m.name})
    jsave(DATA / m.name / "capa_design.json", {**des, "quando": datetime.now(timezone.utc).isoformat()})
    return out


def trocar_capas(limite: int = int(os.environ.get("CAPAS_MAX", "30"))) -> int:
    """A cada 3 dias, troca a capa de todos os vídeos já publicados pelo desenho novo do bloco (cota: 50 por capa)."""
    des = rodizio.desenho_capa()
    if json.loads((HERE / "modo.json").read_text()).get("capa_historia", False):
        des = {**des, "chave": "h1:" + des["chave"]}
    feitas = 0
    os.environ["TRACO_NO_LLM"] = "1"                     # base da capa pelas regras: sem gastar o Gemini
    for h in sorted(history(), key=lambda x: x.get("date", ""), reverse=True):
        vid, day = h.get("video_id"), h.get("date")
        if not vid or not day:
            continue
        d = DATA / day
        cd = jload(d / "capa_design.json", {})
        if cd.get("chave") == des["chave"]:
            continue
        # capa nova (vídeo novo ou repostado, ou trocada por outra rotina) fica pelo menos 3 dias antes de trocar
        try:
            marco = datetime.fromisoformat(cd.get("quando") or h.get("upload_at") or h.get("publish_at") or "")
            antiga = json.loads((HERE / "modo.json").read_text()).get("capa_historia", False) and not str(cd.get("layout", "")).startswith("historia")   # capa genérica antiga: troca já
            if not antiga and datetime.now(timezone.utc) - marco < timedelta(days=3):
                continue
        except ValueError:
            pass
        script, seo = jload(d / "roteiro.json"), jload(d / "seo.json")
        if not script or not seo:
            continue
        if feitas >= limite:
            log(f"capas: limite de {limite} nesta rodada; o resto troca na próxima"); break
        m = MEDIA / day / "capa-rodizio"; m.mkdir(parents=True, exist_ok=True)
        try:
            got = _capa(script, seo, MEDIA / day / "stills", m / "capa.jpg", {"script": script, "dir": m, "log": log, "data_dir": d})
            yt_thumbnail(vid, m / "capa.jpg")
            jsave(d / "capa_design.json", {**got, "quando": datetime.now(timezone.utc).isoformat()})
            feitas += 1
            log(f"capa trocada: {day} {vid} -> {got['layout']}/{got['estilo']}")
        except Exception as e:
            alert(day, "capa-rodizio", f"{type(e).__name__}: {str(e)[:200]}")
            if "quota" in str(e).lower():
                break
    log(f"capas: {feitas} trocadas para o desenho {des['chave']}")
    return 0


def trocar_titulos(limite: int = int(os.environ.get("TITULOS_MAX", "30"))) -> int:
    """A cada 3 dias, título novo (fórmula do bloco, titulos.py) em todo vídeo longo já no ar. 50 unidades de cota cada."""
    import titulos as T
    stf = DATA / "titulos.json"
    st = jload(stf, {})
    b = T.bloco()
    form = T.formula(3 if rodizio.CANAL == "c2" else 0)
    now = datetime.now(timezone.utc)
    vivos = []
    for h in sorted(history(), key=lambda x: x.get("date", ""), reverse=True):
        try:
            when = datetime.fromisoformat(h.get("publish_at", ""))
        except ValueError:
            continue
        if h.get("video_id") and when < now - timedelta(days=3) and st.get(h["video_id"], {}).get("bloco") != b \
                and not st.get(h["video_id"], {}).get("sumiu"):          # vídeo novo/repostado guarda o título 3 dias
            vivos.append(h)
    vivos = vivos[:limite]
    log(f"títulos: bloco {b}, fórmula '{form[0]}', {len(vivos)} vídeos para renomear")
    items = [{"id": h["video_id"], "title": st.get(h["video_id"], {}).get("atual") or h.get("title", ""),
              "about": h.get("topic", ""), "used": st.get(h["video_id"], {}).get("usados", [])[-6:]} for h in vivos]
    new = T.novos_titulos(items, form, lambda sy, us: ask_json(sy, us, temperature=0.8), CANAL.get("nome", "")) if items else {}
    feitos = 0
    for h in vivos:
        t = new.get(h["video_id"])
        if not t:
            continue
        s = st.setdefault(h["video_id"], {"usados": [h.get("title", "")]})
        try:
            if not T.yt_set_title(h["video_id"], t, yt_headers()):
                s["sumiu"] = True
                continue
        except Exception as e:
            alert(h.get("date", ""), "titulo-rodizio", str(e)[:200])
            if "quota" in str(e).lower():
                break
            continue
        s.update(bloco=b, atual=t, formula=form[0], quando=now.isoformat())
        s.setdefault("usados", []).append(t)
        feitos += 1
        log(f"título: {h['date']} {h['video_id']} -> {t}")
    jsave(stf, st)
    log(f"títulos: {feitos} trocados")
    return 0


# ---------------------------------------------------------------- QA
def step_qa(script: dict, voz: dict, seo: dict, m: Path, d: Path, teste: bool) -> dict:
    out = d / "qa.json"
    if out.exists() and jload(out).get("ok"):
        return jload(out)
    problems, video = [], m / "video.mp4"
    pr = json.loads(sh(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)]).stdout)
    dur = float(pr["format"]["duration"])
    v = next(s for s in pr["streams"] if s["codec_type"] == "video")
    if not teste and not 8 * 60 + 5 <= dur <= 14 * 60 + 30:     # teto: canal sem telefone verificado não sobe acima de 15 min
        problems.append(f"duração {dur:.0f}s fora de 8:05 a 14:30")
    if (v["width"], v["height"]) != (W, H):
        problems.append(f"resolução {v['width']}x{v['height']}")
    if not any(s["codec_type"] == "audio" for s in pr["streams"]):
        problems.append("sem áudio")
    det = subprocess.run(["ffmpeg", "-v", "info", "-i", str(video), "-vf", "blackdetect=d=1.0:pix_th=0.08,freezedetect=n=0.001:d=3",
                          "-af", "silencedetect=n=-45dB:d=4", "-f", "null", "-"], capture_output=True, text=True).stderr
    if "black_start" in det:
        problems.append("trecho preto de mais de 1 s")
    if "freeze_start" in det:
        problems.append("imagem congelada por mais de 3 s")
    if voz.get("engine") != "falso" and "silence_start" in det:
        problems.append("silêncio de mais de 4 s")
    base = [p for p in sorted((m / "stills").glob("*.jpg")) if p.stem.isdigit()]   # só a imagem de cada tomada; os quadros de movimento (NNN-mXX, NNN-fXX) repetem de propósito
    hashes = [hashlib.md5(p.read_bytes()).hexdigest() for p in base]
    if len(set(hashes)) < len(hashes) * 0.95:
        problems.append(f"imagens repetidas: {len(hashes) - len(set(hashes))} de {len(hashes)}")
    if not (m / "capa.jpg").exists() or (m / "capa.jpg").stat().st_size > 2_000_000:
        problems.append("capa ausente ou maior que 2 MB")
    ch = seo["chapters"]
    if len(ch) < 3 or ch[0][0] != 0 or any(b[0] - a[0] < 10 for a, b in zip(ch, ch[1:])):
        problems.append("capítulos inválidos para o YouTube")
    verdict = {}
    if not problems:
        from PIL import Image
        files = base; pick = files[:: max(1, len(files) // 12)][:12]
        sheet = Image.new("RGB", (4 * 480, 3 * 270), "black")
        for k, p in enumerate(pick):
            sheet.paste(Image.open(p).convert("RGB").resize((480, 270)), (k % 4 * 480, k // 4 * 270))
        sheet.save(m / "folha.jpg", quality=85)
        text = "\n".join(f"[{c['title']}] " + " ".join(b["say"] for b in c["beats"]) for c in script["chapters"])
        try:
            verdict = ask_json("You are the strict final reviewer of a YouTube channel applying for monetization. "
                               "You reject anything a human editor would be embarrassed to publish.", f"""Review this long-form video before it airs.
Title: {seo['title']}\nThumbnail text: {seo['thumb_text']}\nFull narration:\n{text}\n
Measured facts (do not re-estimate them): the finished video runs {dur / 60:.1f} minutes, the narration has {len(text.split())} words, the video has {len(files)} stills.
The image is a contact sheet with a SAMPLE of 12 of those stills (in order). They are simple stick-figure illustrations on
purpose; short on-screen labels come from the script (key terms, book names, figures) and need not be spoken word for word.
Check: (1) the story is coherent, complete and worth 8+ minutes, no filler or repetition; (2) every number adds up;
(3) advertiser-friendly: no promises of returns, no get-rich-quick, no specific investment advice, no real people;
(4) the title and thumbnail text are truthful to the content; (5) the stills are clean, well drawn, on topic, varied,
with no broken anatomy, garbled text or ugly artifacts.
Reject only for real defects a viewer would notice; length and pacing in minutes are already verified.
Answer JSON: {{"approve": true/false, "confidence": 0.0-1.0, "problems": ["..."], "math_errors": ["..."]}}""",
                               images=[str(m / "folha.jpg")], temperature=0.2)
        except LLMError as e:
            verdict = {"approve": False, "confidence": 0, "problems": [f"revisor indisponível: {e}"[:200]]}
        if not verdict.get("approve") or float(verdict.get("confidence", 0)) < 0.6 or verdict.get("math_errors"):
            problems += [str(x) for x in (verdict.get("problems", []) + verdict.get("math_errors", []))][:8] or ["revisor não aprovou"]
    res = {"ok": not problems, "problems": problems, "duration": round(dur, 1), "verdict": verdict, "motor": visual.NAME}
    jsave(out, res)
    return res


def _cut(t: str, n: int) -> str:
    """Corta em palavra inteira (texto da capa cortado no meio foi reprovado pelo revisor)."""
    t = " ".join(t.split())
    while len(t) > n and " " in t:
        t = t.rsplit(" ", 1)[0]
    return t[:n]


def refazer(day: str) -> int:
    """Tira a data do histórico para o vídeo ser montado e enviado de novo (o roteiro fica)."""
    jsave(DATA / "historico.json", [h for h in history() if h["date"] != day])
    for f in ("qa.json", "pronto.json", "seo.json"):
        (DATA / day / f).unlink(missing_ok=True)
    shutil.rmtree(MEDIA / day, ignore_errors=True)
    log(f"refazer: {day} liberado"); return 0


def mover(de: str, para: str) -> int:
    """Um vídeo agendado para `de` foi ao ar antes (publicado à mão): libera a data para outro vídeo."""
    hist = history()
    if any(h["date"] == para for h in hist) or (DATA / para).exists() and any((DATA / para).iterdir()):
        log(f"mover: {para} já está ocupada"); return 1
    hit = [h for h in hist if h["date"] == de]
    if not hit:
        log(f"mover: nada em {de}"); return 1
    hit[0]["date"] = para
    hit[0]["publish_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    jsave(DATA / "historico.json", hist)
    if (DATA / para).exists():
        (DATA / para).rmdir()
    if (DATA / de).exists():
        (DATA / de).rename(DATA / para)
    shutil.rmtree(MEDIA / para, ignore_errors=True)
    if (MEDIA / de).exists():
        (MEDIA / de).rename(MEDIA / para)
    log(f"mover: {de} -> {para}"); return 0


# ---------------------------------------------------------------- rodada
def next_date() -> str | None:
    done = {h["date"] for h in history()}
    today = datetime.now(timezone.utc).date()
    for k in range(0, int(MODO.get("adiantar_dias", 2)) + 1):
        d = (today + timedelta(days=k)).isoformat()
        hour = int(MODO.get("hora_utc", 20))
        if d not in done and datetime.fromisoformat(d).replace(hour=hour, tzinfo=timezone.utc) > datetime.now(timezone.utc) + timedelta(hours=2):
            return d
    return None


def run(day: str | None, teste: bool):
    day = day or next_date()
    if not day:
        log("nada a fazer: datas adiantadas já prontas"); return 0
    d, m = DATA / day, MEDIA / day
    d.mkdir(parents=True, exist_ok=True); m.mkdir(parents=True, exist_ok=True)
    step = "início"
    try:
        step = "roteiro"; script = step_roteiro(day, d, teste)
        sig = hashlib.md5(json.dumps(script, sort_keys=True).encode()).hexdigest()   # mídia guardada só vale para ESTE roteiro
        if (m / "roteiro.md5").exists() and (m / "roteiro.md5").read_text() == sig:
            pass
        else:
            shutil.rmtree(m, ignore_errors=True); m.mkdir(parents=True, exist_ok=True)
            for f in ("seo.json", "qa.json", "pronto.json"):
                (d / f).unlink(missing_ok=True)
            (m / "roteiro.md5").write_text(sig)
        step = "narração"; voz = step_narracao(script, m)
        step = "montagem"; step_montagem(script, voz, m)
        step = "seo"; seo = step_seo(script, voz, d)
        step = "capa"; step_capa(script, seo, m)
        step = "qa"; qa = step_qa(script, voz, seo, m, d, teste)
        log("QA:", "aprovado" if qa["ok"] else "REPROVADO " + "; ".join(qa["problems"]))
        if not qa["ok"]:
            # um roteiro reprovado não volta: a próxima rodada escreve outro do zero
            if qa.get("verdict") and not teste:
                for f in ("roteiro.json", "seo.json"):
                    (d / f).rename(d / (f + f".reprovado-{int(time.time())}"))
                for f in m.glob("*"):
                    if f.is_file():
                        f.unlink()
            alert(day, "qa", "; ".join(qa["problems"])); return 2
        publish = MODO.get("publicar") and os.environ.get("DRY_RUN", "0") != "1" and not teste
        if publish and visual.NAME not in MODO.get("motores_aprovados", []):
            alert(day, "publicar", f"motor visual '{visual.NAME}' não está aprovado para ir ao ar (modo.json)"); publish = False
        entry = {"date": day, "title": seo["title"], "topic": script["topic"], "duration": qa["duration"], "motor": visual.NAME}
        if script.get("origem_short"):
            entry["origem_short"] = script["origem_short"]["id"]
        if publish:
            step = "publicar"
            when = datetime.fromisoformat(day).replace(hour=int(MODO.get("hora_utc", 20)), tzinfo=timezone.utc)
            pl = yt_playlist()
            desc = seo["description"]
            prev = [h for h in history() if h.get("video_id")]
            if prev:                                     # link clicável para o longo anterior: mais uma sessão de vídeo
                desc += f"\n\nWatch next: {prev[-1]['title']} https://youtu.be/{prev[-1]['video_id']}"
            if pl:
                desc += f"\n\nAll full episodes: https://www.youtube.com/playlist?list={pl}"
            vid = yt_upload(m / "video.mp4", seo["title"], desc[:5000], seo["tags"], when)
            if pl:
                try:
                    yt_playlist_add(pl, vid)
                except Exception as e:
                    alert(day, "playlist", str(e))
            entry.update(video_id=vid, publish_at=when.isoformat())
            try:
                yt_thumbnail(vid, m / "capa.jpg")
            except Exception as e:
                alert(day, "capa", str(e))
            yt_comentar(vid, texto_comentario(seo, prev[-1] if prev else None, pl))
            hist = history() + [entry]; jsave(DATA / "historico.json", hist)
            log(f"agendado no YouTube: https://youtu.be/{vid} para {when.isoformat()}")
        else:
            jsave(d / "pronto.json", {**entry, "publicado": False})
            log("pronto, sem publicar (teste, DRY_RUN, publicar=false ou motor não aprovado)")
        return 0
    except Exception as e:
        alert(day, step, f"{type(e).__name__}: {e}")
        return 1


# ---------------------------------------------------------------- repostagem (pedido do Victor, 04/12)
def _hist_salvar(day: str, entry: dict):
    if (DATA / "historico.json").exists():
        jsave(DATA / "historico.json", [entry if h.get("date") == day else h for h in history()])
    else:
        jsave(DATA / day / "publicado.json", entry)


def yt_privar(video_id: str) -> bool:
    r = requests.put(f"{API}/videos", params={"part": "status"}, headers=yt_headers(), timeout=30,
                     json={"id": video_id, "status": {"privacyStatus": "private"}})
    return r.status_code == 200


def repostar(limite: int = int(os.environ.get("REPOSTAR_MAX", "12"))) -> int:
    """Reenvia TODOS os longos já enviados (no ar ou agendados) como vídeos novos, públicos em minutos, com título,
    descrição, tags e capa CTR novos. O antigo fica privado (ou, se o token não deixa, anotado para tirar no Studio).
    Rodada única por 'onda' (longo/repostar.txt); um vídeo já repostado nesta onda não volta."""
    onda = (HERE / "repostar.txt").read_text().split()[0] if (HERE / "repostar.txt").exists() else "1"
    regf = DATA / "repostados.json"
    reg = jload(regf, {})
    alvo = [h for h in sorted(history(), key=lambda x: x.get("date", "")) if h.get("video_id") and h.get("onda") != onda]
    log(f"repostar: onda {onda}, {len(alvo)} vídeos")
    pl = yt_playlist()
    feitos = 0
    for h in alvo[:limite]:
        day, old = h["date"], h["video_id"]
        d, m = DATA / day, MEDIA / day
        m.mkdir(parents=True, exist_ok=True)
        try:
            script, seo_old = jload(d / "roteiro.json"), jload(d / "seo.json", {})
            if not script:
                log(f"repostar {day}: sem roteiro, pulando"); continue
            voz = step_narracao(script, m)
            step_montagem(script, voz, m)
            ts = int(time.time())
            if (d / "seo.json").exists():
                (d / "seo.json").rename(d / f"seo.json.antigo-{ts}")
            usados = [h.get("title", ""), seo_old.get("title", "")] + list(h.get("titulos_antigos", []))
            seo = step_seo(script, voz, d, evitar=usados)
            for f in (m / "capa.jpg", m / "capa_base.jpg"):
                f.unlink(missing_ok=True)
            step_capa(script, seo, m)
            shutil.copy(m / "capa.jpg", d / "capa.jpg")
            desc = seo["description"]
            prev = [x for x in history() if x.get("video_id") and x.get("date", "") < day]
            if prev:
                desc += f"\n\nWatch next: {prev[-1]['title']} https://youtu.be/{prev[-1]['video_id']}"
            if pl:
                desc += f"\n\nAll full episodes: https://www.youtube.com/playlist?list={pl}"
            when = (datetime.now(timezone.utc) + timedelta(minutes=12)).replace(second=0, microsecond=0)
            vid = yt_upload(m / "video.mp4", seo["title"], desc[:5000], seo["tags"], when)
            try:
                yt_thumbnail(vid, m / "capa.jpg")
            except Exception as e:
                alert(day, "repostar-capa", str(e)[:200])
            if pl:
                try:
                    yt_playlist_add(pl, vid)
                except Exception as e:
                    log("playlist:", e)
            yt_comentar(vid, texto_comentario(seo, prev[-1] if prev else None, pl))
            privado = False
            try:
                privado = yt_privar(old)
            except Exception:
                pass
            entry = {**h, "title": seo["title"], "video_id": vid, "publish_at": when.isoformat(), "onda": onda,
                     "substitui": old, "titulos_antigos": [t for t in usados if t]}
            _hist_salvar(day, entry)
            reg[old] = {"novo": vid, "data": day, "quando": datetime.now(timezone.utc).isoformat(), "privado": privado,
                        "titulo_antigo": h.get("title", ""), "titulo_novo": seo["title"]}
            jsave(regf, reg)
            feitos += 1
            log(f"repostado {day}: {old} -> https://youtu.be/{vid} '{seo['title']}' (antigo {'privado' if privado else 'AINDA NO AR: tirar no Studio'})")
        except Exception as e:
            import traceback
            where = " | ".join(f"{Path(fr.filename).name}:{fr.lineno}" for fr in traceback.extract_tb(e.__traceback__)[-3:])
            alert(day, "repostar", f"{type(e).__name__}: {str(e)[:200]} [{where}]")
            if "quota" in str(e).lower():
                break
    log(f"repostar: {feitos} feitos")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "capas", "titulos", "repostar"])
    ap.add_argument("--date")
    ap.add_argument("--teste", action="store_true")
    ap.add_argument("--mover", default="", help="DE,PARA: muda a data de um vídeo já publicado")
    a = ap.parse_args()
    if not MODO.get("ativo") and not a.date and os.environ.get("GITHUB_EVENT_NAME") == "schedule":
        log("desligado em longo/modo.json"); sys.exit(0)
    if a.cmd == "capas":
        sys.exit(trocar_capas())
    if a.cmd == "titulos":
        if json.loads((HERE / "modo.json").read_text()).get("titulos") is False:   # desligado em 2026-12-05
            log("troca de títulos desligada em longo/modo.json"); sys.exit(0)
        sys.exit(trocar_titulos())
    if a.cmd == "repostar":
        sys.exit(repostar())
    if a.mover:
        sys.exit(refazer(a.mover.split(",")[0]) if a.mover.endswith(",refazer") else mover(*a.mover.split(",")))
    sys.exit(run(a.date, a.teste))
