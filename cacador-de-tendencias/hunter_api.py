"""Interface de conversa do Caçador de Tendências com o Roteirista (agente #2).

O Roteirista importa estas duas funções e as expõe como ferramentas para o Claude dele:
  answer_question(date, slot, question) -> str
  replacement_topic(date, slot, reason, exclude) -> VideoTopic

Ambas usam o handoff do dia + as coletas das últimas 24h. Sem ANTHROPIC_API_KEY,
caem num modo simples (sem LLM) para não travar a linha de produção.
"""
from __future__ import annotations
import json

import config
from schema import DailyHandoff, VideoTopic, TopicPicks
from prompt import SYSTEM_PROMPT
import trend_hunter as th

ROTEIRISTA_MEMORY = config.BASE_DIR.parent / "roteirista" / "data" / "memory.json"


def _handoff(date: str) -> DailyHandoff:
    return DailyHandoff.model_validate_json((config.HANDOFF_DIR / f"{date}.json").read_text())


def _topic(h: DailyHandoff, slot: int) -> VideoTopic:
    for t in h.topics:
        if t.slot == slot:
            return t
    raise ValueError(f"slot {slot} não existe no handoff de {h.date}")


def _signals_brief(n_tags: int = 40, n_videos: int = 30) -> dict:
    ranked, vids, status = th.aggregate(th.load_recent_snapshots())
    return {
        "status": status,
        "top_hashtags": ranked[:n_tags],
        "top_videos": [{"platform": v.platform, "url": v.url, "title": v.title, "views": v.views,
                        "views_per_hour": v.views_per_hour, "hashtags": v.hashtags[:10]} for v in vids[:n_videos]],
    }


def scripted_titles() -> list[str]:
    """Títulos/ângulos já roteirizados pelo Roteirista, se a memória dele existir."""
    try:
        data = json.loads(ROTEIRISTA_MEMORY.read_text())
    except Exception:
        return []
    items = data if isinstance(data, list) else data.get("scripts", data.get("items", []))
    out = []
    for it in items:
        if isinstance(it, dict):
            out += [str(it[k]) for k in ("title", "topic_title", "angle") if it.get(k)]
        elif isinstance(it, str):
            out.append(it)
    return out[-100:]


import os


def _client():
    # Padrão: sem API do Claude (o owner usa a assinatura, não a API). Só usa se pedirem.
    if os.environ.get("HUNTER_USE_CLAUDE_API") != "1":
        raise RuntimeError("Claude API disabled")
    import anthropic
    return anthropic.Anthropic()


def answer_question(date: str, slot: int, question: str) -> str:
    h = _handoff(date)
    topic = _topic(h, slot)
    signals = _signals_brief()
    try:
        resp = _client().beta.messages.create(
            model=config.CLAUDE_MODEL, max_tokens=4000,
            thinking={"type": "adaptive"}, output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            system=SYSTEM_PROMPT + "\n\nNow the script-writer is asking you about one of the topics "
                   "you picked. Answer in English, concisely, using only the signals below. If the data "
                   "does not answer it, say so plainly instead of guessing.",
            messages=[{"role": "user", "content":
                       f"<topic>\n{topic.model_dump_json(indent=1)}\n</topic>\n\n"
                       f"<signals>\n{json.dumps(signals, indent=1)}\n</signals>\n\n"
                       f"Question from the script-writer: {question}"}],
        )
        if resp.stop_reason == "refusal":
            raise RuntimeError("refusal")
        return "".join(b.text for b in resp.content if b.type == "text").strip()
    except Exception as e:
        # modo simples: devolve as evidências do tópico para o roteirista decidir
        ev = "\n".join(f"- {s.platform} {s.kind} {s.ref}: {s.metric}" for s in topic.sources)
        return (f"(answer from collected data)\n"
                f"Why now: {topic.why_now}\nEvidence:\n{ev}\nHashtags: {', '.join(topic.hashtags)}")


def replacement_topic(date: str, slot: int, reason: str, exclude: list[str]) -> VideoTopic:
    """Gera um tópico novo para o slot, diferente dos outros 4 do dia, do histórico e de `exclude`."""
    h = _handoff(date)
    old = _topic(h, slot)
    keep = [t for t in h.topics if t.slot != slot]
    avoid = ([t.working_title for t in h.topics] + [x["title"] for x in th.load_history()]
             + scripted_titles() + list(exclude))
    try:
        ranked, vids, status = th.aggregate(th.load_recent_snapshots())
        top_videos = [{"platform": v.platform, "url": v.url, "title": v.title, "views": v.views,
                       "views_per_hour": v.views_per_hour, "hashtags": v.hashtags[:10]} for v in vids[:30]]
        resp = _client().beta.messages.parse(
            model=config.CLAUDE_MODEL, max_tokens=8000,
            thinking={"type": "adaptive"}, output_config={"effort": config.CLAUDE_EFFORT},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            system=SYSTEM_PROMPT + "\n\nThis time return exactly ONE topic, a replacement for a topic "
                   "the script-writer rejected. It must differ from the other topics of the day and from "
                   "everything in the avoid list.",
            messages=[{"role": "user", "content":
                       f"<rejected_topic reason=\"{reason}\">\n{old.model_dump_json(indent=1)}\n</rejected_topic>\n\n"
                       f"<other_topics_today>\n{json.dumps([t.working_title for t in keep])}\n</other_topics_today>\n\n"
                       f"<avoid>\n{json.dumps(avoid)}\n</avoid>\n\n"
                       f"<top_hashtags>\n{json.dumps(ranked[:40])}\n</top_hashtags>\n\n"
                       f"<top_videos>\n{json.dumps(top_videos)}\n</top_videos>"}],
            output_format=TopicPicks,
        )
        if resp.stop_reason == "refusal" or not resp.parsed_output or not resp.parsed_output.topics:
            raise RuntimeError(f"no topic (stop_reason={resp.stop_reason})")
        new = resp.parsed_output.topics[0]
    except Exception:
        ranked, vids, _ = th.aggregate(th.load_recent_snapshots())
        used_tags = {t.hashtags[0] for t in h.topics if t.hashtags}
        hist = [{"hashtags": [t]} for t in used_tags]
        picks = th.pick_heuristic(ranked, vids, hist)
        if not picks:
            raise RuntimeError("sem sinais suficientes para um tópico substituto")
        new = picks[0]
    new.slot = slot

    # grava a troca no handoff do dia, para o resto da linha ver a versão atual
    h.topics = sorted(keep + [new], key=lambda t: t.slot)
    (config.HANDOFF_DIR / f"{date}.json").write_text(h.model_dump_json(indent=2))
    th.save_history(date, h.topics)
    return new
