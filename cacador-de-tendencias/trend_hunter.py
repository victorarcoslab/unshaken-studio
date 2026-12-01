"""Caçador de Tendências: agente #1 do escritório the studio.

Uso:
  python trend_hunter.py collect           # tira uma "foto" das tendências agora (rodar várias vezes ao dia)
  python trend_hunter.py context           # imprime o briefing do dia (regras + sinais + histórico + formato)
  python trend_hunter.py save picks.json   # valida as 5 pautas escritas pela sessão do Claude e grava o handoff
  python trend_hunter.py select            # plano B sem LLM: escolha heurística das 5 pautas
  python trend_hunter.py demo              # coleta com dados de exemplo (sem chaves, sem internet) + select

Modo padrão (sem API do Claude): uma sessão do Claude (assinatura) segue TREND_HUNTER.md:
collect -> context -> pensa e escreve picks.json -> save.
Opcional: `select --use-claude-api` usa a API do Claude, se um dia houver ANTHROPIC_API_KEY.
"""
from __future__ import annotations
import argparse
import json
import math
import sys
from datetime import datetime, timedelta, timezone

import config
from schema import DailyHandoff, Snapshot, TopicPicks, VideoTopic, SourceRef, VideoSignal, HashtagSignal
from prompt import SYSTEM_PROMPT, build_user_message

GENERIC_TAGS = {"fyp", "foryou", "foryoupage", "viral", "trending", "shorts", "short", "ytshorts",
                "youtubeshorts", "tiktok", "explore", "reels", "shortsvideo", "shortsfeed",
                "viralshorts", "viralvideo", "trend", "subscribe", "motivation"}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


# ---------------- coleta ----------------

def collect(fixture: str | None = None) -> Snapshot:
    if fixture:
        snap = Snapshot.model_validate_json(open(fixture).read())
        snap.collected_at = now_utc().isoformat()
    else:
        snap = Snapshot(collected_at=now_utc().isoformat())
        for name in ("youtube", "tiktok"):
            try:
                mod = __import__(f"sources.{name}", fromlist=["collect"])
                vids, tags = mod.collect()
                snap.videos += vids
                snap.hashtags += tags
                snap.source_status[name] = f"ok ({len(vids)} videos, {len(tags)} hashtags)"
            except Exception as e:  # uma fonte quebrada não derruba a outra
                snap.source_status[name] = f"error: {str(e)[:200]}"
    config.SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    path = config.SNAPSHOT_DIR / f"{now_utc().strftime('%Y%m%dT%H%M%SZ')}.json"
    path.write_text(snap.model_dump_json(indent=1))
    print(f"[collect] {path.name}: {snap.source_status}")
    return snap


def load_recent_snapshots(hours: int = 24) -> list[Snapshot]:
    cutoff = now_utc() - timedelta(hours=hours)
    snaps = []
    for p in sorted(config.SNAPSHOT_DIR.glob("*.json")):
        s = Snapshot.model_validate_json(p.read_text())
        if datetime.fromisoformat(s.collected_at) >= cutoff:
            snaps.append(s)
    return snaps


# ---------------- agregação ----------------

def aggregate(snaps: list[Snapshot]) -> tuple[list[dict], list[VideoSignal], dict]:
    videos: dict[tuple, VideoSignal] = {}
    for s in snaps:  # a foto mais recente de cada vídeo vence
        for v in s.videos:
            videos[(v.platform, v.id)] = v
    vids = sorted(videos.values(), key=lambda v: -(v.views_per_hour or v.views))

    tags: dict[str, dict] = {}

    def entry(t):
        return tags.setdefault(t, {"tag": t, "score": 0.0, "platforms": set(), "videos": 0,
                                   "tiktok_rank": None, "tiktok_posts": None, "yt_views": 0})

    for v in vids:
        for t in v.hashtags:
            if t in GENERIC_TAGS:
                continue
            e = entry(t)
            e["platforms"].add(v.platform)
            e["videos"] += 1
            e["score"] += math.log10(1 + (v.views_per_hour or v.views / 24))
            if v.platform == "youtube":
                e["yt_views"] += v.views
    for s in snaps:
        for h in s.hashtags:
            if h.platform != "tiktok" or h.tag in GENERIC_TAGS:
                continue
            e = entry(h.tag)
            e["platforms"].add("tiktok")
            if h.rank and (e["tiktok_rank"] is None or h.rank < e["tiktok_rank"]):
                e["tiktok_rank"] = h.rank
                e["tiktok_posts"] = h.posts
    for e in tags.values():
        if e["tiktok_rank"]:
            e["score"] += 4 * (101 - min(e["tiktok_rank"], 100)) / 100
        if len(e["platforms"]) > 1:
            e["score"] *= 1.5  # bônus: em alta nas duas plataformas
        e["score"] = round(e["score"], 2)
        e["platforms"] = sorted(e["platforms"])
    ranked = sorted(tags.values(), key=lambda e: -e["score"])

    status: dict[str, str] = {}
    for s in snaps:
        status.update(s.source_status)
    return ranked, vids, status


# ---------------- histórico ----------------

def load_history() -> list[dict]:
    if config.HISTORY_FILE.exists():
        return json.loads(config.HISTORY_FILE.read_text())
    return []


def save_history(date: str, topics: list[VideoTopic]):
    hist = load_history()
    cutoff = (now_utc() - timedelta(days=config.HISTORY_DAYS)).date().isoformat()
    hist = [h for h in hist if h["date"] >= cutoff and h["date"] != date]
    hist += [{"date": date, "title": t.working_title, "hashtags": t.hashtags} for t in topics]
    config.HISTORY_FILE.write_text(json.dumps(hist, indent=1))


# ---------------- seleção ----------------

def pick_with_claude(date, ranked, vids, status, history) -> list[VideoTopic]:
    import anthropic
    client = anthropic.Anthropic()
    top_videos = [{"platform": v.platform, "url": v.url, "title": v.title, "views": v.views,
                   "views_per_hour": v.views_per_hour, "engagement_rate": v.engagement_rate,
                   "hashtags": v.hashtags[:10]} for v in vids[:30]]
    msg = build_user_message(date, ranked[:40], top_videos, [h["title"] for h in history], status)
    resp = client.beta.messages.parse(
        model=config.CLAUDE_MODEL,
        max_tokens=16000,
        thinking={"type": "adaptive"},
        output_config={"effort": config.CLAUDE_EFFORT},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # se o modelo recusar, a API tenta outro modelo automaticamente
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": msg}],
        output_format=TopicPicks,
    )
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        raise RuntimeError(f"Claude não devolveu pautas (stop_reason={resp.stop_reason})")
    topics = resp.parsed_output.topics[: config.VIDEOS_PER_DAY]
    if len(topics) < config.VIDEOS_PER_DAY:
        raise RuntimeError(f"Claude devolveu só {len(topics)} pautas")
    return topics


def pick_heuristic(ranked, vids, history) -> list[VideoTopic]:
    """Sem LLM: as 5 hashtags mais fortes que não foram usadas recentemente."""
    used = {t for h in history for t in h.get("hashtags", [])[:1]}
    topics: list[VideoTopic] = []
    for e in ranked:
        if len(topics) == config.VIDEOS_PER_DAY:
            break
        if e["tag"] in used:
            continue
        related = [v for v in vids if e["tag"] in v.hashtags][:3]
        others = [r["tag"] for r in ranked if r["tag"] != e["tag"]][:5]
        lead = related[0].title if related else f"#{e['tag']}"
        topics.append(VideoTopic(
            slot=len(topics) + 1,
            working_title=f"What everyone gets wrong about #{e['tag']}",
            angle=f"Fresh take on the trend behind '{lead}'",
            summary=f"Short video riding the #{e['tag']} trend. Written by heuristic mode; the script agent should refine it.",
            why_now=f"#{e['tag']} scored {e['score']} across {', '.join(e['platforms'])} ({e['videos']} top videos"
                    + (f", TikTok rank {e['tiktok_rank']}" if e["tiktok_rank"] else "") + ").",
            format="explainer", target_length_sec=70,
            hook_options=[f"Stop scrolling if you care about {e['tag']}.",
                          f"Nobody tells you this about {e['tag']}.",
                          f"Here's why {e['tag']} is everywhere today."],
            key_points=["Hook with the trend", "Context: why it is everywhere", "The insight most people miss", "A concrete example", "One actionable takeaway", "Call to follow"],
            hashtags=[e["tag"]] + others[:4] + ["stoicism", "mindset"],
            sources=[SourceRef(platform=v.platform, kind="video", ref=v.url,
                               metric=f"{v.views:,} views, {v.views_per_hour:,.0f}/h") for v in related]
                    or [SourceRef(platform=e["platforms"][0], kind="hashtag", ref=e["tag"], metric=f"score {e['score']}")],
            trend_score=min(100, int(e["score"] * 3.5)),
            confidence="low",
            risk_flags=["heuristic pick: review angle before scripting", "fact-check every quote and attribution"],
        ))
    return topics


def select(use_claude: bool = False, pub_date: str | None = None) -> DailyHandoff:
    snaps = load_recent_snapshots()
    if not snaps:
        sys.exit("[select] nenhuma coleta nas últimas 24h; rode `collect` antes")
    ranked, vids, status = aggregate(snaps)
    date = pub_date or now_utc().date().isoformat()
    history = [h for h in load_history() if h["date"] != date]

    method = "heuristic"
    if use_claude:
        try:
            topics = pick_with_claude(date, ranked, vids, status, history)
            method = "claude"
        except Exception as e:
            print(f"[select] Claude falhou ({str(e)[:200]}); usando heurística")
            topics = pick_heuristic(ranked, vids, history)
    else:
        topics = pick_heuristic(ranked, vids, history)

    handoff = DailyHandoff(
        date=date, generated_at=now_utc().isoformat(), niche=config.NICHE, region=config.REGION,
        method=method, snapshots_used=len(snaps), source_status=status, topics=topics,
        top_hashtags=[{k: e[k] for k in ("tag", "score", "platforms")} for e in ranked[:20]],
    )
    config.HANDOFF_DIR.mkdir(parents=True, exist_ok=True)
    out = config.HANDOFF_DIR / f"{date}.json"
    out.write_text(handoff.model_dump_json(indent=2))
    save_history(date, topics)
    print(f"[select] {out} ({method}):")
    for t in topics:
        print(f"  {t.slot}. {t.working_title}  [{t.format}, score {t.trend_score}]")
    return handoff


def _signals_for_prompt():
    snaps = load_recent_snapshots()
    if not snaps:      # canal estoico: nicho evergreen, segue sem sinais
        return [], [], [], {"youtube": "no data collected", "tiktok": "no data collected"}
    ranked, vids, status = aggregate(snaps)
    top_videos = [{"platform": v.platform, "url": v.url, "title": v.title, "views": v.views,
                   "views_per_hour": v.views_per_hour, "engagement_rate": v.engagement_rate,
                   "hashtags": v.hashtags[:10]} for v in vids[:30]]
    return snaps, ranked, top_videos, status


def _lead_note(date: str) -> str:
    lead = (datetime.fromisoformat(date).date() - now_utc().date()).days
    if lead <= 0:
        return ""
    return (f"\n\nIMPORTANT: these videos are published on {date}, {lead} day(s) after today. "
            "The studio keeps a 3-day buffer. Prefer evergreen or slow-burn trends that will still be relevant "
            "on the publish date; avoid news that will be stale by then, and avoid tying a title to 'today'.")


def context(pub_date: str | None = None) -> str:
    """Briefing completo para a sessão do Claude escolher as pautas (substitui a chamada de API)."""
    from hunter_api import scripted_titles
    snaps, ranked, top_videos, status = _signals_for_prompt()
    date = pub_date or now_utc().date().isoformat()
    recent = [h["title"] for h in load_history() if h["date"] != date] + scripted_titles()
    try:  # every topic ever chosen (all dates, drawer included), not only the last 14 days
        import topic_dedup
        recent += [i["title"] for i in topic_dedup.corpus(date) if i["src"] == "topic"]
    except Exception:
        pass
    recent = list(dict.fromkeys(recent))
    out = (
        "# TREND HUNTER BRIEFING\n\n## Your instructions\n\n" + SYSTEM_PROMPT + _lead_note(date)
        + "\n\n## Data\n\n"
        + build_user_message(date, ranked[:40], top_videos, recent, status)
        + "\n\n## Output\n\nWrite a JSON file shaped like {\"topics\": [5 topics]} matching this JSON Schema, "
        "then run `python trend_hunter.py save <file>`:\n\n"
        + json.dumps(TopicPicks.model_json_schema(), indent=1)
    )
    out += "\n\n## Performance learnings (Performance Analyst)\n\n" + _analyst_brief()
    print(out)
    return out


def _analyst_brief() -> str:
    """O que o Analista de Desempenho aprendeu sobre pautas anteriores. Nunca falha."""
    import subprocess
    analyst = config.BASE_DIR.parent / "analista-de-desempenho" / "analyst.py"
    try:
        r = subprocess.run([sys.executable, str(analyst), "brief", "--for", "trend_hunter"],
                           cwd=analyst.parent, capture_output=True, text=True, timeout=120)
        txt = (r.stdout or "").strip()
        return txt or "(no learnings yet)"
    except Exception as e:
        return f"(analyst unavailable: {str(e)[:100]})"


def save(path: str, pub_date: str | None = None) -> DailyHandoff:
    raw = sys.stdin.read() if path == "-" else open(path).read()
    picks = TopicPicks.model_validate_json(raw)
    topics = sorted(picks.topics, key=lambda t: t.slot)
    problems = []
    if len(topics) != config.VIDEOS_PER_DAY:
        problems.append(f"need exactly {config.VIDEOS_PER_DAY} topics, got {len(topics)}")
    if sorted(t.slot for t in topics) != list(range(1, config.VIDEOS_PER_DAY + 1)):
        problems.append("slots must be 1..5, each once")
    for t in topics:
        if not 60 <= t.target_length_sec <= 90:
            problems.append(f"slot {t.slot}: target_length_sec must be 60-90")
        if not 4 <= len(t.key_points) <= 6:
            problems.append(f"slot {t.slot}: key_points must be 4-6")
        if len(t.hook_options) < 3:
            problems.append(f"slot {t.slot}: need 3 hook_options")
        if not 5 <= len(t.hashtags) <= 8:
            problems.append(f"slot {t.slot}: hashtags must be 5-8")
        # canal estoico: nicho evergreen; sem sinais coletados aceita tema evergreen marcado como tal
        evergreen_ok = t.confidence == "low" and any("evergreen" in f.lower() for f in t.risk_flags)
        if not t.sources and not evergreen_ok:
            problems.append(f"slot {t.slot}: cite at least one source (or confidence low + risk flag 'evergreen pick: no trend signals')")
        t.hashtags = [h.lstrip("#").lower() for h in t.hashtags]
    titles = [t.working_title.lower() for t in topics]
    if len(set(titles)) != len(titles):
        problems.append("duplicate working_title")
    try:  # never the same / a very similar topic as anything already chosen, written or posted (the owner 2026-11-28)
        import topic_dedup
        problems += topic_dedup.problems_for([t.model_dump() for t in topics], pub_date or now_utc().date().isoformat())
    except Exception as e:
        print(f"[save] dedup check skipped: {e}", file=sys.stderr)
    if problems:
        sys.exit("[save] rejected:\n- " + "\n- ".join(problems))

    snaps, ranked, _, status = _signals_for_prompt()
    date = pub_date or now_utc().date().isoformat()
    handoff = DailyHandoff(
        date=date, generated_at=now_utc().isoformat(), niche=config.NICHE, region=config.REGION,
        method="session", snapshots_used=len(snaps), source_status=status, topics=topics,
        top_hashtags=[{k: e[k] for k in ("tag", "score", "platforms")} for e in ranked[:20]],
    )
    config.HANDOFF_DIR.mkdir(parents=True, exist_ok=True)
    out = config.HANDOFF_DIR / f"{date}.json"
    out.write_text(handoff.model_dump_json(indent=2))
    save_history(date, topics)
    print(f"[save] {out}")
    for t in topics:
        print(f"  {t.slot}. {t.working_title}")
    return handoff


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["collect", "context", "save", "select", "demo"])
    ap.add_argument("file", nargs="?", help="para save: arquivo JSON com as pautas, ou - para stdin")
    ap.add_argument("--date", help="data de PUBLICAÇÃO (AAAA-MM-DD); padrão hoje")
    ap.add_argument("--use-claude-api", action="store_true", help="select via API do Claude (opcional)")
    a = ap.parse_args()
    if a.cmd == "collect":
        collect()
    elif a.cmd == "context":
        context(a.date)
    elif a.cmd == "save":
        if not a.file:
            sys.exit("uso: python trend_hunter.py save picks.json")
        save(a.file, a.date)
    elif a.cmd == "select":
        select(a.use_claude_api, a.date)
    elif a.cmd == "demo":
        collect(fixture=str(config.BASE_DIR / "fixtures" / "sample_snapshot.json"))
        select(False)


if __name__ == "__main__":
    main()
