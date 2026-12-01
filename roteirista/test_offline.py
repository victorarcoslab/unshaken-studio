"""Testes sem API: duração, anti-repetição e a ponte com o Caçador."""
import json, sys, tempfile
from pathlib import Path
import config as C
from schema import ScriptDraft, Script
from memory import Memory
from validate import assemble, check
from hunter_link import _hunter_api

day = "2026-11-27"
draft = ScriptDraft.model_validate(json.loads(Path("fixtures/example_script.json").read_text()))
mem = Memory(Path(tempfile.mkdtemp()) / "memory.json")

s = assemble(draft, 1, "What everyone gets wrong about #moneytips")
errs = check(s, mem, day, [])
print(f"1) exemplo: {s['word_count']} palavras, ~{s['est_duration_sec']} s, erros={errs}")
assert not errs and C.WORDS_MIN <= s["word_count"] <= C.WORDS_MAX
Script.model_validate(s); mem.add(day, s)

# roteiro curto demais
short = draft.model_copy(update={"beats": draft.beats[:3]})
e = check(assemble(short, 2, "x"), mem, day, [])
print("2) curto:", [x[:60] for x in e]); assert any("Too short" in x for x in e)

# quase igual a um roteiro antigo (outro dia), com hook levemente mudado
dup = draft.model_copy(update={"hook": "This guy saved three hundred bucks on Black Friday and still lost money.", "hook_type": "contrarian", "structure": "myth_bust"})
e = check(assemble(dup, 1, "x"), mem, "2026-12-03", [])
print("3) repetido:", [x[:70] for x in e]); assert any("Too similar" in x for x in e) and any("Hook too close" in x for x in e)

# mesmo tipo de hook/estrutura no mesmo dia
e = check(assemble(draft.model_copy(update={"hook": "Your budget app is lying to you about groceries."}), 2, "x"), Memory(Path(tempfile.mkdtemp()) / "m.json"), day, [s])
print("   tom repetido:", any("Tone" in x for x in e)); assert any("Tone" in x for x in e)
print("4) padrão repetido no dia:", [x[:60] for x in e]); assert any("hook_type" in x for x in e)

e = check(assemble(draft, 3, "x"), mem, "2026-12-01", [])
print("4b) personagem repetido:", any("Character name" in x for x in e)); assert any("Character name" in x for x in e)
e = check(assemble(draft.model_copy(update={"title": "She saved $900 on Cyber Monday and lost $1,200"}), 3, "x"), mem, "2026-12-01", [])
print("4c) fórmula de título repetida:", any("same formula" in x for x in e)); assert any("same formula" in x for x in e)
print("5) padrões recentes:", mem.recent_patterns(day))

if not (C.HUNTER_HANDOFF_DIR / f"{day}.json").exists():
    print("7) pulado: o Caçador ainda não gerou o handoff de hoje"); print("tudo ok"); sys.exit()
ans = _hunter_api("answer_question", date=day, slot=1, question="What evidence supports this topic?")
print("7) Caçador respondeu (hunter_api):", (ans or "")[:200].replace("\n", " "))
assert isinstance(ans, str)
print("tudo ok")
