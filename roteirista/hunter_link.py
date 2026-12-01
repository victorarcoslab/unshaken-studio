"""A "conversa" entre o Roteirista e o Caçador de Tendências.

O Roteirista pode (a) perguntar algo sobre um tópico e (b) pedir um tópico substituto.
Se o Caçador expuser cacador-de-tendencias/hunter_api.py com
    answer_question(date, slot, question) -> str
    replacement_topic(date, slot, reason, exclude) -> VideoTopic | dict
essas funções são usadas (rodando num subprocesso, para não misturar os módulos
config/schema dos dois agentes). Senão, um fallback responde no papel do Caçador,
usando o handoff do dia e o snapshot mais recente como evidência.
"""
from __future__ import annotations
import json, subprocess, sys
from config import HUNTER_DIR, HUNTER_SNAPSHOT_DIR, CLAUDE_MODEL

_CALL = """
import json, sys
import hunter_api
req = json.loads(sys.stdin.read())
fn = getattr(hunter_api, req.pop("fn"))
out = fn(**req)
if hasattr(out, "model_dump"): out = out.model_dump()
print(json.dumps(out))
"""


def _hunter_api(fn: str, **kwargs):
    if not (HUNTER_DIR / "hunter_api.py").exists():
        return None
    try:
        p = subprocess.run([sys.executable, "-c", _CALL], cwd=HUNTER_DIR, input=json.dumps({"fn": fn, **kwargs}),
                           capture_output=True, text=True, timeout=600)
        if p.returncode == 0 and p.stdout.strip():
            return json.loads(p.stdout.strip().splitlines()[-1])
        print(f"[hunter_api] {fn} falhou: {p.stderr[-400:]}", file=sys.stderr)
    except Exception as e:  # noqa: BLE001 - qualquer falha cai no fallback
        print(f"[hunter_api] {fn} erro: {e}", file=sys.stderr)
    return None


def _latest_snapshot_summary(max_items: int = 25) -> str:
    snaps = sorted(HUNTER_SNAPSHOT_DIR.glob("*.json"))
    if not snaps:
        return "(no snapshots available)"
    s = json.loads(snaps[-1].read_text())
    vids = sorted(s.get("videos", []), key=lambda v: -v.get("views_per_hour", 0))[:max_items]
    tags = s.get("hashtags", [])[:max_items]
    return json.dumps({"collected_at": s.get("collected_at"),
                       "videos": [{k: v.get(k) for k in ("platform", "title", "url", "views", "views_per_hour", "hashtags")} for v in vids],
                       "hashtags": [{k: h.get(k) for k in ("platform", "tag", "rank", "posts", "views")} for h in tags]})


_HUNTER_PERSONA = ("You are the Trend Hunter, agent #1 of the studio's content studio (channel Unshaken Tales: "
                   "Stoicism for everyday life, English, US audience). The Scriptwriter is asking you about a topic you "
                   "picked today. Answer briefly and concretely from the evidence given. If the evidence does "
                   "not support something, say so plainly instead of inventing it.")


class HunterLink:
    def __init__(self, client, handoff: dict):
        self.client = client
        self.handoff = handoff
        self.log: list[dict] = []

    def ask(self, slot: int, question: str) -> str:
        ans = _hunter_api("answer_question", date=self.handoff["date"], slot=slot, question=question)
        via = "hunter_api"
        if not isinstance(ans, str):
            via = "fallback"
            topic = next((t for t in self.handoff["topics"] if t["slot"] == slot), {})
            r = self.client.messages.create(
                model=CLAUDE_MODEL, max_tokens=4000, system=_HUNTER_PERSONA,
                output_config={"effort": "low"},
                messages=[{"role": "user", "content":
                           f"<your_topic>\n{json.dumps(topic)}\n</your_topic>\n"
                           f"<top_hashtags>\n{json.dumps(self.handoff.get('top_hashtags', [])[:20])}\n</top_hashtags>\n"
                           f"<latest_snapshot>\n{_latest_snapshot_summary()}\n</latest_snapshot>\n\n"
                           f"Scriptwriter's question: {question}"}])
            ans = "".join(b.text for b in r.content if b.type == "text").strip()
        self.log.append({"slot": slot, "question": question, "answer": ans, "via": via})
        return ans

    def replacement(self, slot: int, reason: str, exclude: list[str]) -> dict | None:
        new = _hunter_api("replacement_topic", date=self.handoff["date"], slot=slot, reason=reason, exclude=exclude)
        via = "hunter_api"
        if not isinstance(new, dict):
            via = "fallback"
            old = next((t for t in self.handoff["topics"] if t["slot"] == slot), {})
            r = self.client.messages.create(
                model=CLAUDE_MODEL, max_tokens=8000, system=_HUNTER_PERSONA,
                output_config={"effort": "medium", "format": {"type": "json_schema", "schema": _TOPIC_SCHEMA}},
                messages=[{"role": "user", "content":
                           f"The Scriptwriter rejected this topic: {json.dumps(old)}\nReason: {reason}\n"
                           f"Do not propose anything close to: {json.dumps(exclude)}\n"
                           f"<top_hashtags>\n{json.dumps(self.handoff.get('top_hashtags', [])[:30])}\n</top_hashtags>\n"
                           f"<latest_snapshot>\n{_latest_snapshot_summary()}\n</latest_snapshot>\n\n"
                           "Pick one replacement topic for a 60-90 second animated story video, same slot."}])
            if r.stop_reason != "end_turn":
                return None
            new = json.loads(next(b.text for b in r.content if b.type == "text"))
        new["slot"] = slot
        self.log.append({"slot": slot, "replacement_reason": reason, "new_topic": new.get("working_title"), "via": via})
        return new


_TOPIC_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["working_title", "angle", "summary", "why_now", "format", "hook_options", "key_points", "hashtags", "risk_flags"],
    "properties": {
        "working_title": {"type": "string"}, "angle": {"type": "string"}, "summary": {"type": "string"},
        "why_now": {"type": "string"},
        "format": {"type": "string", "enum": ["listicle", "explainer", "story", "myth_vs_fact", "how_to",
                                               "news_reaction", "comparison", "challenge"]},
        "hook_options": {"type": "array", "items": {"type": "string"}},
        "key_points": {"type": "array", "items": {"type": "string"}},
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "risk_flags": {"type": "array", "items": {"type": "string"}},
    },
}
