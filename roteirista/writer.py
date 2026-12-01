"""MODO API (opcional, NÃO usado: o the owner preferiu não usar a API do Claude; ver cli.py e SCRIPTWRITER.md).

Roteirista (agente #2): transforma as 5 pautas do Caçador em 5 roteiros de 60-90 s.

Uso:
    python writer.py                      # usa o handoff de hoje do Caçador
    python writer.py --date 2026-11-27
    python writer.py --handoff fixtures/sample_handoff.json --no-save-memory

Precisa de credencial da API da Anthropic (ANTHROPIC_API_KEY ou `ant auth login`).
"""
from __future__ import annotations
import argparse, copy, json, sys
from datetime import date, datetime, timezone
from pathlib import Path

import anthropic
from pydantic import ValidationError

import config as C
from schema import ScriptDraft, Script, DailyScripts
from memory import Memory, similarity
from prompt import SYSTEM_PROMPT, build_topic_message
from hunter_link import HunterLink
from validate import word_count, assemble, check


# ---------------- validação (sem LLM, testável offline) ----------------

# ---------------- ferramentas para o Claude ----------------

def _strict(schema: dict) -> dict:
    """Ajusta o JSON schema do pydantic para strict tool use."""
    s = copy.deepcopy(schema)
    def walk(n):
        if isinstance(n, dict):
            n.pop("title", None); n.pop("default", None)
            if n.get("type") == "object" and "properties" in n:
                n["additionalProperties"] = False
                n["required"] = list(n["properties"])
            for v in n.values(): walk(v)
        elif isinstance(n, list):
            for v in n: walk(v)
    walk(s)
    return s


TOOLS = [
    {"name": "ask_trend_hunter", "strict": True,
     "description": "Ask the Trend Hunter (agent #1) a short, specific question about this topic: the evidence behind it, "
                    "a fresher angle, what the trending videos actually say. Use only when the answer would change the script.",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["question"],
                      "properties": {"question": {"type": "string"}}}},
    {"name": "check_similarity", "strict": True,
     "description": "Compare a draft voice-over and hook against every past script. Returns the closest matches with scores 0-1. "
                    f"Full-script scores >= {C.SIMILARITY_REJECT} or hook scores >= {C.HOOK_SIMILARITY_REJECT} will be rejected.",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["voiceover", "hook"],
                      "properties": {"voiceover": {"type": "string"}, "hook": {"type": "string"}}}},
    {"name": "request_replacement", "strict": True,
     "description": "Ask the Trend Hunter for a different topic for this slot, when this one cannot make a strong 60+ second "
                    "video or overlaps past scripts too much. Give the concrete reason.",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["reason"],
                      "properties": {"reason": {"type": "string"}}}},
    {"name": "submit_script", "strict": True,
     "description": "Submit the finished script. The tool counts words, estimates duration and checks similarity; "
                    "if it returns an error, fix exactly what it says and submit again.",
     "input_schema": _strict(ScriptDraft.model_json_schema())},
]


class Replace(Exception):
    def __init__(self, reason): self.reason = reason


def write_one(client, topic: dict, day: str, memory: Memory, today_done: list[dict], hunter: HunterLink,
              can_replace: bool) -> dict | None:
    messages = [{"role": "user", "content": build_topic_message(
        topic, day, today_done, memory.recent_patterns(day), memory.recent_hooks_and_titles(today=day))}]
    questions, fixes, last = 0, 0, None
    for _ in range(14):
        r = client.beta.messages.create(
            model=C.CLAUDE_MODEL, max_tokens=16000, system=SYSTEM_PROMPT, tools=TOOLS, messages=messages,
            output_config={"effort": C.CLAUDE_EFFORT},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        if r.stop_reason == "refusal":
            print(f"  slot {topic['slot']}: modelo recusou ({r.stop_details}).", file=sys.stderr)
            return None
        messages.append({"role": "assistant", "content": r.content})
        calls = [b for b in r.content if b.type == "tool_use"]
        if not calls:
            messages.append({"role": "user", "content": "Call submit_script with the finished script."})
            continue
        results = []
        for b in calls:
            out, is_err = "", False
            if b.name == "ask_trend_hunter":
                questions += 1
                if questions > C.MAX_HUNTER_QUESTIONS:
                    out, is_err = "Question limit reached for this script. Write with what you have.", True
                else:
                    out = hunter.ask(topic["slot"], b.input["question"])
            elif b.name == "check_similarity":
                out = json.dumps({"full_script": memory.most_similar(b.input["voiceover"], today=day),
                                  "hook": memory.most_similar(b.input["hook"], field="hook", today=day),
                                  "word_count": word_count(b.input["voiceover"]),
                                  "est_duration_sec": round(word_count(b.input["voiceover"]) / C.WORDS_PER_SEC, 1)})
            elif b.name == "request_replacement":
                if can_replace:
                    raise Replace(b.input["reason"])
                out, is_err = "No replacements left today. Find the strongest angle in this topic.", True
            elif b.name == "submit_script":
                try:
                    script = assemble(ScriptDraft.model_validate(b.input), topic["slot"], topic.get("working_title", ""))
                except ValidationError as e:
                    out, is_err = f"Invalid script format: {e}", True
                else:
                    errs = check(script, memory, day, today_done)
                    last = script
                    if not errs:
                        return script
                    fixes += 1
                    if fixes >= C.MAX_FIX_ROUNDS:
                        script["status"], script["review_notes"] = "needs_review", errs
                        return script
                    out, is_err = "Rejected:\n- " + "\n- ".join(errs), True
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": out, "is_error": is_err})
        messages.append({"role": "user", "content": results})
    if last:
        last["status"], last["review_notes"] = "needs_review", ["Ran out of turns before passing all checks."]
    return last


def run(handoff_path: Path, save_memory: bool = True) -> Path:
    handoff = json.loads(handoff_path.read_text())
    day = handoff["date"]
    client = anthropic.Anthropic()
    memory = Memory()
    hunter = HunterLink(client, handoff)
    done, replacements = [], 0
    used_titles = [t["working_title"] for t in handoff["topics"]] + [m["topic_title"] for m in memory.window(today=day)]
    for topic in sorted(handoff["topics"], key=lambda t: t["slot"])[:C.SCRIPTS_PER_DAY]:
        print(f"slot {topic['slot']}: {topic['working_title']}")
        while True:
            try:
                s = write_one(client, topic, day, memory, done, hunter, replacements < C.MAX_REPLACEMENTS_PER_DAY)
                break
            except Replace as rep:
                replacements += 1
                print(f"  pediu outro tópico: {rep.reason}")
                new = hunter.replacement(topic["slot"], rep.reason, used_titles)
                if not new:
                    replacements = C.MAX_REPLACEMENTS_PER_DAY  # segue com o original, sem novas trocas
                    continue
                topic = new
                used_titles.append(new.get("working_title", ""))
        if s is None:
            continue
        s["hunter_dialogue"] = [d for d in hunter.log if d["slot"] == topic["slot"]]
        Script.model_validate(s)
        done.append(s)
        memory.add(day, s)
        print(f"  ok: {s['word_count']} palavras, ~{s['est_duration_sec']} s, {s['hook_type']}/{s['structure']}, {s['status']}")
    out = DailyScripts(date=day, generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                       source_handoff=str(handoff_path), words_per_sec_assumed=C.WORDS_PER_SEC,
                       scripts=[Script.model_validate(s) for s in done])
    C.SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    path = C.SCRIPTS_DIR / f"{day}.json"
    path.write_text(out.model_dump_json(indent=1))
    if save_memory:
        memory.save()
    print(f"{len(done)} roteiros -> {path}")
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=date.today().isoformat())
    ap.add_argument("--handoff", type=Path)
    ap.add_argument("--no-save-memory", action="store_true")
    a = ap.parse_args()
    run(a.handoff or C.HUNTER_HANDOFF_DIR / f"{a.date}.json", save_memory=not a.no_save_memory)
