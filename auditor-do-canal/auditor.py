#!/usr/bin/env python3
"""Channel Auditor (agent #11) — Unshaken Tales, focused on monetization.

    python auditor.py check  --date D [--slot N] [--json]   # quick check of one date's videos (also run inside QA)
    python auditor.py run    [--date D] [--offline]         # weekly full audit: progress, policies, repetition
    python auditor.py brief  --for scriptwriter|seo|video_creator|narrator|publisher|trend_hunter|quality
    python auditor.py orders [--agent A] [--all]            # work orders sent to the agents
    python auditor.py close  ID "what was done"             # an agent closes an order it fixed
    python auditor.py summary                               # 2-4 lines for the Office Manager's daily report
    python auditor.py status

Reads every agent's files (never edits them). Writes only inside auditor-do-canal/data/.
No paid API: YouTube Data/Analytics through the Publisher's own token (free quota).
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import policy as P

HERE = Path(__file__).resolve().parent
A = HERE.parent                                  # agentes/
DATA = HERE / "data"
ORDERS = DATA / "orders.json"
HISTORY = DATA / "channel_history.json"
TIKTOK_MANUAL = DATA / "tiktok_manual.json"     # optional: {"followers": n, "views_30d": n, "updated": "..."}
SLOTS = range(1, 7)                              # slot 6 = optional hot-trend extra
UTC = dt.timezone.utc


# ----------------------------------------------------------------------------- helpers
def load(p: Path, default=None):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return default


def save(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1))
    tmp.replace(p)


def now() -> dt.datetime:
    return dt.datetime.now(UTC)


def today() -> str:
    return now().date().isoformat()


def by_slot(items) -> dict:
    out = {}
    for it in items or []:
        try:
            out[int(it.get("slot"))] = it
        except Exception:
            pass
    return out


def norm(s) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9$%' -]+", " ", str(s or "").lower())).strip()


def has_term(text: str, term: str) -> bool:
    t = norm(text)
    for safe in P.AD_SAFE_PHRASES:
        t = t.replace(safe, " ")
    return re.search(r"(?<![a-z0-9])" + term.replace(" ", r"\s+") + r"(?![a-z0-9])", t) is not None


def negated(text: str, term: str) -> bool:
    """True when the phrase is used to debunk (a negation right next to it), not to promise."""
    t = norm(text)
    hits = [m.start() for m in re.finditer(r"(?<![a-z0-9])" + term.replace(" ", r"\s+") + r"(?![a-z0-9])", t)]
    if not hits:
        return False
    # one clear debunk next to the phrase ("free money apps aren't free") marks the whole video as a debunk
    for h in hits:
        win = " " + t[max(0, h - 40): h + len(term) + 40] + " "
        if any(f" {n} " in win for n in P.NEGATIONS):
            return True
    return False


def fid(*parts) -> str:
    return hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:10]


def F(rule, ok, detail, agent, fix="none", sev="block", scope="video", day=None, slot=None) -> dict:
    return {"id": fid(rule, day if scope == "video" else "", slot, agent), "rule": rule, "ok": bool(ok), "severity": sev, "detail": detail,
            "agent": agent, "fix": None if ok else fix, "scope": scope, "date": day, "slot": slot}


def probe_duration(mp4: Path) -> float | None:
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                              str(mp4)], capture_output=True, text=True, timeout=30).stdout.strip()
        return float(out)
    except Exception:
        return None


# ----------------------------------------------------------------------------- one video
class Video:
    """Everything known about one date/slot, read from the agents' files."""

    def __init__(self, day: str, slot: int):
        self.day, self.slot = day, slot
        self.script = by_slot((load(A / "roteirista/data/scripts" / f"{day}.json", {}) or {}).get("scripts")).get(slot)
        self.seo = by_slot((load(A / "rei-do-seo/data/seo" / f"{day}.json", {}) or {}).get("items")).get(slot)
        vdir = A / "criador-de-videos/data/videos" / day
        self.vitem = by_slot((load(vdir / "manifest.json", {}) or {}).get("items")).get(slot)
        self.mp4 = vdir / f"slot-{slot}.mp4"
        self.narr = by_slot((load(A / "narrador/data/audio" / day / "manifest.json", {}) or {}).get("items")).get(slot)

    @property
    def exists(self) -> bool:
        return bool(self.script or self.seo or self.vitem)

    def voiceover(self) -> str:
        return " ".join(b.get("voiceover", "") for b in (self.script or {}).get("beats", []))

    def hook(self) -> str:
        s = self.script or {}
        return s.get("hook") or ((s.get("beats") or [{}])[0].get("voiceover", ""))

    def duration(self) -> tuple[float | None, str]:
        if self.vitem and self.vitem.get("status") == "ready" and self.mp4.exists():
            d = probe_duration(self.mp4) or self.vitem.get("duration_sec")
            return (float(d), "vídeo") if d else (None, "")
        if self.narr and self.narr.get("duration_sec"):
            return float(self.narr["duration_sec"]), "narração"
        if self.script and self.script.get("est_duration_sec"):
            return float(self.script["est_duration_sec"]), "roteiro (estimativa)"
        return None, ""


def video_findings(day: str, slot: int) -> list[dict]:
    """Per-video monetization checks. Only failing items are returned. `fix` uses QA's fix names."""
    v = Video(day, slot)
    if not v.exists:
        return []
    out: list[dict] = []
    add = lambda *a, **k: out.append(F(*a, day=day, slot=slot, **k))  # noqa: E731

    # 1. length: TikTok Creator Rewards pays only for videos longer than 1 minute
    d, src = v.duration()
    if d is not None:
        if d < P.MIN_SEC_TIKTOK:
            add("duração > 60 s (TikTok Creator Rewards)", False,
                f"{d:.1f}s pelo {src}: o TikTok não paga vídeos de até 1 minuto", "scriptwriter", "script")
        elif d < P.SAFE_SEC:
            add("margem de duração", False, f"{d:.1f}s pelo {src}: perto do limite de 60 s; mire 65 s+",
                "scriptwriter", "none", sev="warn")
        if d > P.MAX_SEC:
            add("duração ≤ 3 min (Shorts)", False, f"{d:.1f}s: acima de 3 min não conta como Short", "scriptwriter",
                "script")

    seo = v.seo or {}
    yt, tt = seo.get("youtube") or {}, seo.get("tiktok") or {}
    title, desc = yt.get("title", ""), yt.get("description", "")
    cover, caption = tt.get("cover_text", ""), tt.get("caption", "")
    script_title = (v.script or {}).get("title", "")
    head = " ".join([title, cover, script_title, v.hook()])          # what decides ad suitability
    body = " ".join([desc, caption, " ".join(yt.get("tags", [])), v.voiceover()])

    # 2. advertiser-friendly words
    for cat, terms in P.AD_UNFRIENDLY.items():
        hit_h = [t for t in terms if has_term(head, t)]
        hit_b = [t for t in terms if has_term(body, t) and t not in hit_h]
        if hit_h:
            agent = "seo" if any(has_term(" ".join([title, cover]), t) for t in hit_h) else "scriptwriter"
            add(f"anúncios: sem '{cat}' no título/capa/gancho", False,
                f"palavras {hit_h} no título, capa ou gancho dão anúncio limitado (ícone amarelo)",
                agent, "seo" if agent == "seo" else "script")
        if hit_b:
            add(f"anúncios: '{cat}' no corpo", False, f"palavras {hit_b} na fala/descrição: troque se não for essencial",
                "scriptwriter", "none", sev="warn")

    # 3. sure-money promises (scams/deceptive practices + ad policy for financial content)
    every = head + " " + body
    scam = [t for t in P.SCAMMY if has_term(every, t)]
    if scam:
        meta = " ".join([title, cover, desc, caption])
        in_meta = [t for t in scam if has_term(meta, t)]
        debunk = all(negated(every, t) for t in scam)  # every scam term is used in a debunk
        add("sem promessa de dinheiro garantido", False,
            f"{scam}: política de golpes/práticas enganosas" + (" (parece desmentido: ok, mas evite no título)" if debunk else ""),
            "seo" if in_meta else "scriptwriter", "none" if debunk else ("seo" if in_meta else "script"),
            sev="warn" if debunk else "block")
    promo = [t for t in P.PROMO_RISK if has_term(every, t)]
    if promo:
        add("explicar, nunca promover cripto/aposta/trading", False, f"{promo}", "scriptwriter", "script")

    # 4. metadata
    if seo:
        if not any(x in desc.lower() for x in P.DISCLAIMERS):
            add("aviso legal (YouTube)", False, "falta na descrição", "seo", "seo")
        if not any(x in caption.lower() for x in P.DISCLAIMERS):
            add("aviso legal (TikTok)", False, "falta na legenda", "seo", "seo")
        tags = re.findall(r"(?<!\w)#\w+", desc)
        if len(tags) > P.YT_HASHTAGS_IGNORED_OVER:
            add("hashtags ≤ 15 (YouTube)", False, f"{len(tags)} hashtags: o YouTube ignora todas", "seo", "seo")
        elif len(tags) > P.YT_HASHTAGS_GOOD:
            add("hashtags ≤ 5", False, f"{len(tags)} hashtags na descrição", "seo", "none", sev="warn")
        tag_chars = sum(len(t) + (2 if " " in t else 0) for t in yt.get("tags", [])) + max(len(yt.get("tags", [])) - 1, 0)
        if tag_chars > P.YT_TAGS_CHARS_MAX:
            add("tags ≤ 500 caracteres", False, f"{tag_chars} caracteres", "seo", "seo")
        if len(title) > P.YT_TITLE_MAX:
            add("título ≤ 100", False, f"{len(title)} caracteres", "seo", "seo")
        letters = [c for c in title if c.isalpha()]
        if letters and sum(c.isupper() for c in letters) / len(letters) > P.CLICKBAIT_CAPS_RATIO:
            add("título sem CAIXA ALTA", False, f"'{title}'", "seo", "seo")
        if title.count("!") >= 2 or title.count("?") >= 3:
            add("título sem pontuação exagerada", False, f"'{title}'", "seo", "none", sev="warn")

    # 5. value: inauthentic-content rule asks for real substance in every video
    if v.script is not None and "takeaway" in v.script and not (v.script.get("takeaway") or "").strip():
        add("ensina algo concreto (takeaway)", False, "roteiro sem takeaway", "scriptwriter", "script", sev="warn")
    return out


def check_date(day: str, slot: int | None = None) -> dict:
    res = {}
    for s in ([slot] if slot else SLOTS):
        if not Video(day, s).exists:
            continue
        res[s] = video_findings(day, s)
    out = {"date": day, "checked_at": now().isoformat(timespec="seconds"),
           "slots": {str(k): v for k, v in res.items()}}
    if slot is None:
        save(DATA / "checks" / f"{day}.json", out)
    return out


def qa_results(day: str, slot: int) -> list[dict]:
    """Same checks in the shape of qualidade/checks.py results (used by QA's check_monetization)."""
    out = []
    for f in video_findings(day, slot):
        out.append({"name": f"monetização: {f['rule']}", "ok": False,
                    "severity": "fail" if f["severity"] == "block" and f["fix"] not in (None, "none") else "warn",
                    "detail": f["detail"], "agent": f["agent"] if f["agent"] != "scriptwriter" else "scriptwriter",
                    "fix": f["fix"] if f["fix"] not in (None, "none") else None})
    return out


# ----------------------------------------------------------------------------- channel data
def yt_client():
    p = str(A / "publicador")
    if p not in sys.path:
        sys.path.insert(0, p)
    import config as PC  # noqa: E402  (publicador/config.py)
    from platforms import youtube as yt  # noqa: E402
    return PC, yt


def yt_channel(offline: bool) -> dict:
    """Subscribers, views, Shorts views 90 d, uploads, channel flags. Falls back to posts.json."""
    posts = load(A / "publicador/data/posts.json", []) or []
    yposts = [p for p in posts if p.get("platform") == "youtube"]
    cut90 = (now() - dt.timedelta(days=90)).isoformat()
    public90 = [p for p in yposts if p.get("state") == "published" and (p.get("publish_at_utc") or "") >= cut90]
    snap_views = sum(((p.get("snapshots") or [{}])[-1].get("views") or 0) for p in public90)
    info = {"source": "posts.json", "subs": None, "views_total": None, "shorts_views_90d": snap_views,
            "public_uploads_90d": len(public90), "scheduled": sum(p.get("state") == "scheduled" for p in yposts),
            "daily_views_28d": None, "flags": {}, "videos": {}, "errors": []}
    if offline:
        return info
    try:
        import requests
        PC, yt = yt_client()
        if not PC.youtube_ready():
            info["errors"].append("YouTube sem credenciais")
            return info
        r = requests.get(f"{yt.API}/channels", params={"part": "snippet,statistics,status", "mine": "true"},
                         headers=yt._h(), timeout=30)
        r.raise_for_status()
        ch = r.json()["items"][0]
        st, sn = ch.get("statistics", {}), ch.get("snippet", {})
        info.update(source="YouTube API", channel_id=ch["id"], subs=int(st.get("subscriberCount", 0)),
                    views_total=int(st.get("viewCount", 0)), video_count=int(st.get("videoCount", 0)),
                    country=sn.get("country"), description=sn.get("description", ""),
                    flags={k: ch.get("status", {}).get(k) for k in
                           ("madeForKids", "selfDeclaredMadeForKids", "isChannelMonetizationEnabled",
                            "longUploadsStatus", "privacyStatus")})
        end = now().date()
        q = {"ids": "channel==MINE", "startDate": (end - dt.timedelta(days=90)).isoformat(), "endDate": end.isoformat(),
             "metrics": "views,estimatedMinutesWatched", "dimensions": "creatorContentType"}
        r = requests.get(yt.ANALYTICS, params=q, headers=yt._h(), timeout=30)
        if r.status_code == 200:
            rows = {row[0]: row[1:] for row in r.json().get("rows", [])}
            sv = int((rows.get("SHORTS") or [0])[0])
            info["shorts_views_90d"] = max(sv, snap_views)        # Analytics lags 1-3 days; take the larger
            info["long_watch_hours_90d"] = round(sum(int(v[1]) for k, v in rows.items() if k != "SHORTS") / 60, 1)
        q.update(startDate=(end - dt.timedelta(days=28)).isoformat(), metrics="views", dimensions="day")
        r = requests.get(yt.ANALYTICS, params=q, headers=yt._h(), timeout=30)
        if r.status_code == 200 and r.json().get("rows"):
            rows = r.json()["rows"]
            info["daily_views_28d"] = round(sum(int(x[1]) for x in rows) / max(len(rows), 1), 1)
        ids = [p["platform_id"] for p in yposts if p.get("platform_id")]
        if ids:
            info["videos"] = yt.stats(ids)
    except Exception as e:  # noqa: BLE001
        info["errors"].append(f"YouTube: {str(e)[:200]}")
    return info


def history_add(ch: dict) -> list[dict]:
    h = load(HISTORY, []) or []
    h.append({"t": now().isoformat(timespec="seconds"), "subs": ch.get("subs"),
              "shorts_views_90d": ch.get("shorts_views_90d"), "views_total": ch.get("views_total")})
    h = h[-400:]
    save(HISTORY, h)
    return h


def eta(current, target, per_day) -> str:
    if current is None:
        return "?"
    if current >= target:
        return "atingido"
    if not per_day or per_day <= 0:
        return "sem ritmo medido ainda"
    days = (target - current) / per_day
    return f"~{int(days)} dias no ritmo atual" if days < 3650 else "muito longe no ritmo atual"


def progress(ch: dict, hist: list[dict]) -> dict:
    per_day_views = ch.get("daily_views_28d")
    if not per_day_views:
        first = next((h for h in hist if h.get("shorts_views_90d") is not None), None)
        if first and len(hist) > 1:
            days = (now() - dt.datetime.fromisoformat(first["t"])).total_seconds() / 86400
            if days >= 1:
                per_day_views = (ch.get("shorts_views_90d", 0) - first["shorts_views_90d"]) / days
    subs_rate = None
    olds = [h for h in hist if h.get("subs") is not None]
    if len(olds) > 1:
        days = (dt.datetime.fromisoformat(olds[-1]["t"]) - dt.datetime.fromisoformat(olds[0]["t"])).total_seconds() / 86400
        if days >= 1:
            subs_rate = (olds[-1]["subs"] - olds[0]["subs"]) / days
    sv, subs = ch.get("shorts_views_90d"), ch.get("subs")
    yff, yads = P.YPP["fan_funding"], P.YPP["ads"]
    tk = load(TIKTOK_MANUAL, {}) or {}
    return {
        "youtube_fan_funding": {"subs": [subs, yff["subs"], eta(subs, yff["subs"], subs_rate)],
                                "shorts_views_90d": [sv, yff["shorts_views_90d"], eta(sv, yff["shorts_views_90d"], per_day_views)],
                                "public_uploads_90d": [ch.get("public_uploads_90d"), yff["public_uploads_90d"], ""]},
        "youtube_ads": {"subs": [subs, yads["subs"], eta(subs, yads["subs"], subs_rate)],
                        "shorts_views_90d": [sv, yads["shorts_views_90d"], eta(sv, yads["shorts_views_90d"], per_day_views)]},
        "tiktok_rewards": {"followers": [tk.get("followers"), P.TIKTOK_REWARDS["followers"], ""],
                           "views_30d": [tk.get("views_30d"), P.TIKTOK_REWARDS["views_30d"], ""]},
        "rates": {"shorts_views_per_day": per_day_views, "subs_per_day": subs_rate},
        "needed_daily_views_10M_in_90d": round(P.YPP["ads"]["shorts_views_90d"] / 90),
    }


# ----------------------------------------------------------------------------- channel-level audit
def window_videos(day: str) -> list[Video]:
    d0 = dt.date.fromisoformat(day)
    out = []
    for i in range(-P.WINDOW_DAYS, 4):
        d = (d0 + dt.timedelta(days=i)).isoformat()
        for s in SLOTS:
            v = Video(d, s)
            if v.script or v.vitem:
                out.append(v)
    return out


def title_shape(t: str) -> str:
    t = norm(t)
    t = re.sub(r"\$?\d[\d,.]*(k|m|b|%)?", "N", t)
    w = t.split()
    return " ".join(w[:3]) if w else ""


def shares(values) -> tuple[str, float, int]:
    vals = [v for v in values if v]
    if not vals:
        return "", 0.0, 0
    k, n = collections.Counter(vals).most_common(1)[0]
    return k, n / len(vals), len(vals)


def channel_findings(day: str, ch: dict) -> list[dict]:
    out: list[dict] = []
    add = lambda *a, **k: out.append(F(*a, scope="channel", day=day, **k))  # noqa: E731
    vids = window_videos(day)
    checks = [
        ("tipo de gancho", [(v.script or {}).get("hook_type") for v in vids], P.MAX_SHARE_HOOK, "scriptwriter"),
        ("estrutura", [(v.script or {}).get("structure") for v in vids], P.MAX_SHARE_STRUCTURE, "scriptwriter"),
        ("molde de título", [title_shape(((v.seo or {}).get("youtube") or {}).get("title") or (v.script or {}).get("title"))
                             for v in vids], P.MAX_SHARE_TITLE_SHAPE, "seo"),
        ("abertura da fala (3 primeiras palavras)", [" ".join(norm(v.hook()).split()[:3]) for v in vids],
         P.MAX_SHARE_OPENING, "scriptwriter"),
        ("trilha musical", [((v.vitem or {}).get("audio") or {}).get("music") for v in vids], P.MAX_SHARE_MUSIC,
         "video_creator"),
        ("variante visual", [(v.vitem or {}).get("visual_variant") for v in vids], P.MAX_SHARE_VISUAL, "video_creator"),
    ]
    rep = {}
    for name, vals, lim, agent in checks:
        k, sh, n = shares(vals)
        rep[name] = {"top": k, "share": round(sh, 2), "n": n}
        if n >= P.MIN_VIDEOS_FOR_SHARE and sh > lim:
            add(f"conteúdo inautêntico: {name} variado", False,
                f"'{k}' em {sh:.0%} dos últimos {n} vídeos (máx. {lim:.0%}): parece molde/produção em massa",
                agent, "none", sev="warn")
    ch["repetition"] = rep

    # systematic: scripts that come out too short once narrated (TikTok pays only over 60 s)
    short = []
    for v in vids:
        if v.day < day:
            continue
        d, _ = v.duration()
        if d is not None and d < P.SAFE_SEC:
            short.append(f"{v.day[5:]}#{v.slot} {d:.1f}s")
    if len(short) >= 3:
        add("roteiros longos o bastante para a voz", False,
            f"{len(short)} vídeos dos próximos dias com menos de {P.SAFE_SEC:.0f} s ({', '.join(short[:6])}): a estimativa "
            "de duração do roteiro está otimista; escreva ~10 palavras a mais (mire 65-80 s narrados)",
            "scriptwriter", "none", sev="warn")

    # posted videos: rejected / blocked / not public when they should be
    posts = {p.get("platform_id"): p for p in load(A / "publicador/data/posts.json", []) or [] if p.get("platform_id")}
    for vid, s in (ch.get("videos") or {}).items():
        p = posts.get(vid, {})
        if s.get("upload_status") in ("rejected", "failed") or s.get("rejection"):
            add("vídeo aceito pelo YouTube", False, f"{p.get('key')} '{p.get('title')}': {s.get('upload_status')} "
                f"{s.get('rejection') or ''}", "publisher", "none")
        if p.get("state") == "published" and s.get("privacy") not in ("public", None):
            add("vídeo publicado está público", False, f"{p.get('key')}: privacidade {s.get('privacy')}",
                "publisher", "none", sev="warn")

    # channel flags
    fl = ch.get("flags") or {}
    if fl.get("madeForKids") or fl.get("selfDeclaredMadeForKids"):
        add("canal não é 'feito para crianças'", False, "marcado como infantil: sem anúncios personalizados",
            "publisher", "none")
    if ch.get("description") is not None and not any(x in ch["description"].lower() for x in P.DISCLAIMERS):
        add("aviso legal na descrição do canal", False, "a descrição do canal não tem aviso legal ('For education...')",
            "publisher", "none", sev="warn")

    # publisher config (AI label, synthetic flag)
    try:
        PC, _ = yt_client()
        if not PC.TT_AIGC:
            add("TikTok: rótulo 'gerado por IA'", False, "TIKTOK_AIGC_LABEL=0 no Publicador", "publisher", "none")
        if PC.YT_CATEGORY_ID != "27":
            add("categoria Educação", False, f"categoria {PC.YT_CATEGORY_ID}", "publisher", "none", sev="warn")
    except Exception:
        pass
    kits = sorted((A / "publicador/tiktok-manual").glob("*/LEIA.md"))
    if kits and not re.search(r"(?i)gerado por ia|ai-generated", kits[-1].read_text(errors="ignore")):
        add("kit TikTok lembra o rótulo de IA", False, f"{kits[-1].parent.name}/LEIA.md sem o lembrete", "publisher",
            "none", sev="warn")

    # music/fonts: only our own synthesized beds and OFL fonts
    music = A / "criador-de-videos/assets/music"
    foreign = [p.name for p in music.glob("*") if p.is_file() and not re.fullmatch(r"bed-\d+\.wav", p.name)]
    if foreign:
        add("só música própria (gen_music.py)", False, f"arquivos estranhos em assets/music: {foreign[:5]}",
            "video_creator", "none")
    fonts = [p.name for p in (A / "criador-de-videos/assets/fonts").glob("*")
             if p.is_file() and not re.match(r"(Montserrat|Nunito)-", p.name)]
    if fonts:
        add("fontes com licença livre (OFL)", False, f"fontes sem licença conhecida: {fonts}", "video_creator", "none",
            sev="warn")

    # cadence: at most 1 YouTube post per 60 min (spam signals)
    sched = sorted(p.get("publish_at_utc") for p in posts.values() if p.get("platform") == "youtube" and p.get("publish_at_utc"))
    close = 0
    for a, b in zip(sched, sched[1:]):
        try:
            if (dt.datetime.fromisoformat(b) - dt.datetime.fromisoformat(a)).total_seconds() < 3600:
                close += 1
        except Exception:
            pass
    if close:
        add("≥ 60 min entre posts no YouTube", False, f"{close} pares de posts com menos de 1 h", "publisher", "none",
            sev="warn")
    return out


# ----------------------------------------------------------------------------- orders
def sync_orders(findings: list[dict], scope_dates: set[str] | None = None, channel_run: bool = False) -> dict:
    """Open an order per failing finding; resolve the ones that no longer fail in the same scope."""
    o = load(ORDERS, {}) or {}
    t = now().isoformat(timespec="seconds")
    seen = set()
    for f in findings:
        # video problems become orders only when they block; warnings stay in the report and the standing rules
        if f["agent"] in ("none", None) or (f["scope"] == "video" and f["severity"] != "block"):
            continue
        seen.add(f["id"])
        cur = o.get(f["id"])
        if cur and cur.get("state") == "open":
            cur.update(last_seen=t, detail=f["detail"], count=cur.get("count", 1) + 1)
        elif not cur or cur.get("state") == "resolved":
            o[f["id"]] = {**{k: f[k] for k in ("rule", "detail", "agent", "fix", "severity", "scope", "date", "slot")},
                          "first_seen": t, "last_seen": t, "count": 1, "state": "open"}
    for k, cur in o.items():
        if cur.get("state") != "open" or k in seen:
            continue
        if (channel_run and cur.get("scope") == "channel") or \
           (scope_dates and cur.get("scope") == "video" and cur.get("date") in scope_dates):
            cur.update(state="resolved", resolved_at=t, note="não aparece mais na auditoria")
    save(ORDERS, o)
    return o


def open_orders(agent: str | None = None) -> list[tuple[str, dict]]:
    o = load(ORDERS, {}) or {}
    return sorted(((k, v) for k, v in o.items() if v.get("state") == "open" and (not agent or v["agent"] == agent)),
                  key=lambda kv: (kv[1].get("severity") != "block", kv[1].get("date") or "", kv[1].get("slot") or 0))


# ----------------------------------------------------------------------------- weekly run + report
def risk_level(findings) -> str:
    blocks = [f for f in findings if f["severity"] == "block"]
    warns = [f for f in findings if f["severity"] == "warn"]
    inauth = [f for f in findings if f["rule"].startswith("conteúdo inautêntico")]
    if blocks or len(inauth) >= 3:
        return "ALTO"
    if inauth or len(warns) >= 5:
        return "MÉDIO"
    return "BAIXO"


def fmt_num(x) -> str:
    return "?" if x is None else f"{x:,}".replace(",", ".")


def run(day: str, offline: bool = False) -> dict:
    ch = yt_channel(offline)
    hist = history_add(ch) if not offline else (load(HISTORY, []) or [])
    prog = progress(ch, hist)
    d0 = dt.date.fromisoformat(day)
    dates = [(d0 + dt.timedelta(days=i)).isoformat() for i in range(-7, 4)]
    vf = []
    for d in dates:
        c = check_date(d)
        for lst in c["slots"].values():
            vf += lst
    cf = channel_findings(day, ch)
    allf = vf + cf
    # upcoming videos (not yet posted) get orders; past ones are history only
    future = [f for f in vf if f["date"] >= day]
    sync_orders(future + cf, scope_dates={d for d in dates if d >= day}, channel_run=True)
    risk = risk_level([f for f in allf if f.get("date", day) >= (d0 - dt.timedelta(days=7)).isoformat()])

    # milestone: YPP within reach -> the only thing that needs the owner's own account
    ypp = []
    yff = prog["youtube_fan_funding"]
    if all(v[0] is not None and v[0] >= v[1] for v in yff.values()):
        ypp.append("YouTube: requisitos do YPP (nível fãs) atingidos: entrar no Studio > Ganhar dinheiro e aplicar.")
    if all(v[0] is not None and v[0] >= v[1] for v in prog["youtube_ads"].values()):
        ypp.append("YouTube: requisitos de ANÚNCIOS atingidos: aplicar no Studio > Ganhar dinheiro (AdSense + 2FA).")
    tk = prog["tiktok_rewards"]
    if all(v[0] is not None and v[0] >= v[1] for v in tk.values()):
        ypp.append("TikTok: requisitos do Creator Rewards atingidos: entrar em Ferramentas de criador > Creator Rewards.")

    audit = {"date": day, "at": now().isoformat(timespec="seconds"), "risk": risk, "channel": ch, "progress": prog,
             "findings": allf, "owner_actions": ypp, "rules_verified": P.RULES_VERIFIED}
    save(DATA / "audits" / f"{day}.json", audit)
    write_report(audit)
    return audit


def write_report(a: dict) -> str:
    ch, pr = a["channel"], a["progress"]
    L = [f"# Auditoria do canal · {dt.date.fromisoformat(a['date']).strftime('%d/%m/%Y')} · Unshaken Tales", "",
         f"**Risco para a monetização: {a['risk']}**", ""]
    L.append("## Caminho até ganhar dinheiro")
    def row(lbl, v):
        cur, tgt, e = v
        pct = f" ({cur / tgt:.1%})" if cur is not None and tgt else ""
        return f"- {lbl}: {fmt_num(cur)} / {fmt_num(tgt)}{pct}" + (f" · {e}" if e else "")
    yff, yads, tk = pr["youtube_fan_funding"], pr["youtube_ads"], pr["tiktok_rewards"]
    L += ["**YouTube, nível 1 (fãs: membros, Super Thanks)**", row("Inscritos", yff["subs"]),
          row("Views de Shorts em 90 dias", yff["shorts_views_90d"]), row("Vídeos públicos em 90 dias", yff["public_uploads_90d"]),
          "**YouTube, nível 2 (anúncios / receita dos Shorts)**", row("Inscritos", yads["subs"]),
          row("Views de Shorts em 90 dias", yads["shorts_views_90d"]),
          f"- Para 10 milhões em 90 dias são precisos ~{fmt_num(pr['needed_daily_views_10M_in_90d'])} views por dia"
          f" (hoje: {fmt_num(round(pr['rates']['shorts_views_per_day'])) if pr['rates']['shorts_views_per_day'] else '?'} por dia).",
          "**TikTok Creator Rewards**", row("Seguidores", tk["followers"]), row("Views em 30 dias", tk["views_30d"]),
          "- Só vídeos com mais de 1 minuto rendem; o TikTok ainda está no modo manual (sem números pela API).", ""]
    if a.get("owner_actions"):
        L += ["## ⚠️ Precisa da sua conta"] + [f"- {x}" for x in a["owner_actions"]] + [""]
    blocks = [f for f in a["findings"] if f["severity"] == "block"]
    warns = [f for f in a["findings"] if f["severity"] == "warn"]
    L.append("## Problemas que bloqueiam monetização")
    L += [f"- {f['date']} vídeo {f['slot']}: {f['rule']} ({f['detail']}) → {P.AGENTS.get(f['agent'], f['agent'])}"
          if f.get("slot") else f"- {f['rule']}: {f['detail']} → {P.AGENTS.get(f['agent'], f['agent'])}" for f in blocks] or ["- Nenhum."]
    L += ["", "## Alertas"]
    L += [f"- {f['date']} vídeo {f['slot']}: {f['rule']} ({f['detail']})" if f.get("slot") else f"- {f['rule']}: {f['detail']}"
          for f in warns[:15]] or ["- Nenhum."]
    L += ["", "## Repetição (regra de conteúdo inautêntico do YouTube)"]
    for k, v in (ch.get("repetition") or {}).items():
        L.append(f"- {k}: mais usado '{v['top']}' em {v['share']:.0%} de {v['n']} vídeos")
    oo = open_orders()
    L += ["", f"## Ordens abertas para os agentes ({len(oo)})"]
    L += [f"- [{k}] {P.AGENTS.get(v['agent'], v['agent'])}: {v['rule']}" + (f" ({v['date']} vídeo {v['slot']})" if v.get("slot") else "")
          for k, v in oo[:20]] or ["- Nenhuma."]
    if ch.get("errors"):
        L += ["", "Observações: " + "; ".join(ch["errors"])]
    L += ["", f"_Regras conferidas em {a['rules_verified']}. Fonte dos números: {ch.get('source')}._"]
    text = "\n".join(L) + "\n"
    (DATA / "reports").mkdir(parents=True, exist_ok=True)
    (DATA / "reports" / f"{a['date']}.md").write_text(text)
    return text


def summary() -> str:
    audits = sorted((DATA / "audits").glob("*.json"))
    if not audits:
        return "- Auditor do canal: primeira auditoria ainda não rodou."
    a = load(audits[-1], {})
    pr = a.get("progress", {})
    ads = pr.get("youtube_ads", {})
    subs, sv = ads.get("subs", [None])[0], ads.get("shorts_views_90d", [None])[0]
    oo = open_orders()
    blocks = [v for _, v in oo if v.get("severity") == "block"]
    L = [f"- Risco de monetização: **{a.get('risk')}** (auditoria de {dt.date.fromisoformat(a['date']).strftime('%d/%m')}). "
         f"YouTube: {fmt_num(subs)}/1.000 inscritos, {fmt_num(sv)}/10.000.000 views de Shorts em 90 dias."]
    if oo:
        L.append(f"- {len(oo)} {'correção pedida' if len(oo) == 1 else 'correções pedidas'} aos agentes"
                 + (f", {len(blocks)} {'bloqueia' if len(blocks) == 1 else 'bloqueiam'} vídeo" if blocks else "")
                 + ": " + "; ".join(f"{P.AGENTS.get(v['agent'], v['agent'])} – {v['rule']}" for _, v in oo[:3]))
    for x in a.get("owner_actions") or []:
        L.append(f"- ⚠️ {x}")
    return "\n".join(L)


def brief(agent: str) -> str:
    L = ["Channel Auditor (monetization rules, always on):"]
    L += [f"- {r}" for r in P.STANDING.get(agent, [])]
    oo = open_orders(agent)
    if oo:
        L.append("Open work orders from the Channel Auditor (fix, then `python ../auditor-do-canal/auditor.py close ID \"done\"`):")
        L += [f"- [{k}] {v['rule']}: {v['detail']}" + (f" ({v['date']} slot {v['slot']})" if v.get("slot") else "")
              for k, v in oo[:10]]
    return "\n".join(L)


# ----------------------------------------------------------------------------- CLI
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "run", "brief", "orders", "close", "summary", "status"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--date", default=today())
    ap.add_argument("--slot", type=int)
    ap.add_argument("--for", dest="agent")
    ap.add_argument("--agent")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()

    if a.cmd == "check":
        c = check_date(a.date, a.slot)
        sync_orders([f for lst in c["slots"].values() for f in lst], scope_dates={a.date} if not a.slot else None)
        if a.json:
            print(json.dumps(c, ensure_ascii=False, indent=1))
        nblock = 0
        for s, lst in c["slots"].items():
            b = [f for f in lst if f["severity"] == "block"]
            nblock += len(b)
            print(f"slot {s}: " + ("ok" if not lst else f"{len(b)} BLOCK, {len(lst) - len(b)} warn"))
            for f in lst:
                print(f"   {'BLOCK' if f['severity'] == 'block' else 'warn '} {f['rule']}: {f['detail']} → {f['agent']}")
        sys.exit(1 if nblock else 0)
    elif a.cmd == "run":
        au = run(a.date, a.offline)
        print((DATA / "reports" / f"{a.date}.md").read_text())
        print(f"risco={au['risk']} findings={len(au['findings'])} ordens_abertas={len(open_orders())}")
    elif a.cmd == "brief":
        print(brief(a.agent or "scriptwriter"))
    elif a.cmd == "orders":
        o = load(ORDERS, {}) or {}
        for k, v in sorted(o.items(), key=lambda kv: kv[1].get("first_seen", "")):
            if (a.all or v.get("state") == "open") and (not a.agent or v["agent"] == a.agent):
                print(f"[{k}] {v['state']:<8} {v['severity']:<5} {v['agent']:<13} {v['rule']} — {v['detail']}"
                      + (f" ({v['date']} slot {v['slot']})" if v.get("slot") else ""))
    elif a.cmd == "close":
        if not a.args:
            sys.exit('uso: close ID "o que foi feito"')
        o = load(ORDERS, {}) or {}
        if a.args[0] not in o:
            sys.exit("ordem não encontrada")
        o[a.args[0]].update(state="resolved", resolved_at=now().isoformat(timespec="seconds"),
                            note=" ".join(a.args[1:]) or "fechada pelo agente")
        save(ORDERS, o)
        print("fechada (a próxima auditoria reabre se o problema continuar)")
    elif a.cmd == "summary":
        print(summary())
    elif a.cmd == "status":
        audits = sorted((DATA / "audits").glob("*.json"))
        print(f"última auditoria: {audits[-1].stem if audits else 'nunca'}  ordens abertas: {len(open_orders())}")
        print(summary())


if __name__ == "__main__":
    main()
