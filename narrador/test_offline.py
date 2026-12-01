"""Teste sem rede e sem créditos: python test_offline.py"""
import json
from pathlib import Path
import config as C
from narrator import run

m = json.loads(run(Path(__file__).parent / "fixtures" / "sample_scripts.json", None, mock=True).read_text())
assert m["mock"] is True
for it in m["items"]:
    assert it["status"] in ("ready", "needs_review"), it["review_notes"]
    assert C.MIN_SEC <= it["duration_sec"] <= C.MAX_SEC
    ws = it["words"]
    assert all(a["start"] <= b["start"] for a, b in zip(ws, ws[1:])), "palavras fora de ordem"
    assert [b["section"] for b in it["beats"]][0] == "hook"
    covered = [i for c in it["caption_chunks"] for i in c["word_ids"]]
    assert covered == list(range(len(ws))), "toda palavra aparece em exatamente uma legenda"
    assert max(len(c["word_ids"]) for c in it["caption_chunks"]) <= C.CHUNK_MAX_WORDS + 2
print("ok")
