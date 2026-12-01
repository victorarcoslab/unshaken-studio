"""Teste offline: nada sai para a internet. python test_offline.py"""
import json
import os
import shutil
import tempfile
from pathlib import Path

os.environ["PUBLISHER_MOCK"] = "1"
os.environ["TIKTOK_ENABLED"] = "1"
import config as C  # noqa: E402
import publisher as P  # noqa: E402

tmp = Path(tempfile.mkdtemp())
C.MOCK = True
C.VIDEOS_DIR, C.SEO_DIR, C.DATA = tmp / "videos", tmp / "seo", tmp / "data"
P.LEDGER = C.DATA / "posts.json"
day = "2030-01-07"
(C.VIDEOS_DIR / day).mkdir(parents=True)
C.SEO_DIR.mkdir()
vitems, sitems = [], []
for slot in range(1, 6):
    (C.VIDEOS_DIR / day / f"slot-{slot}.mp4").write_bytes(os.urandom(2048))
    status = "needs_review" if slot == 4 else "ready"
    vitems.append({"slot": slot, "title": f"Video {slot}", "status": status, "video": f"slot-{slot}.mp4",
                   "duration_sec": 75})
    sitems.append({"slot": slot, "status": "ready", "review_notes": [],
                   "video_title_from_script": "Other title" if slot == 5 else f"Video {slot}",
                   "video_file": f"/x/slot-{slot}.mp4",
                   "youtube": {"title": f"T{slot}", "description": "d #shorts", "tags": ["a"]},
                   "tiktok": {"caption": "c", "hashtags": ["money"]}})
(C.VIDEOS_DIR / day / "manifest.json").write_text(json.dumps({"items": vitems}))
(C.SEO_DIR / f"{day}.json").write_text(json.dumps({"items": sitems}))

# aval do Agente de Qualidade: todos "pass" para o arquivo exato
P.QA_DIR = tmp / "qa"
P.QA_DIR.mkdir()
qa = {"items": [{"slot": n, "status": "pass", "reasons": [],
                 "sha256": P.sha256(C.VIDEOS_DIR / day / f"slot-{n}.mp4")} for n in range(1, 6)]}
(P.QA_DIR / f"{day}.json").write_text(json.dumps(qa))
qa_bad = json.loads(json.dumps(qa))
qa_bad["items"][0]["sha256"] = "0" * 64
qa_bad["items"][1].update(status="needs_review", reasons=["voz do vídeo = narração do roteiro de hoje"])
(P.QA_DIR / f"{day}.json").write_text(json.dumps(qa_bad))
_, sk = P.candidates(day)
assert any("slot 1" in x and "mudou depois" in x for x in sk), sk
assert any("slot 2" in x and "QA needs_review" in x for x in sk), sk
(P.QA_DIR / f"{day}.json").write_text(json.dumps(qa))

# Revisor Geral: sem revisão (data longe) espera; reprovado nunca sai; aprovado para o mesmo arquivo sai
P.REVIEW_DIR = tmp / "reviews"
P.REVIEW_DIR.mkdir()
_, sk = P.candidates(day)
assert all("revisão final" in x for x in sk if "slot 1" in x or "slot 2" in x), sk
rv = {"items": [{"slot": n, "result": "pass", "verdict_sha256": P.sha256(C.VIDEOS_DIR / day / f"slot-{n}.mp4")}
                for n in range(1, 6)]}
rv["items"][2].update(result="fail", notes="same hook as slot 1")
(P.REVIEW_DIR / f"{day}.json").write_text(json.dumps(rv))
_, sk = P.candidates(day)
assert any("slot 3" in x and "Revisor Geral" in x for x in sk), sk
rv["items"][2]["result"] = "pass"
(P.REVIEW_DIR / f"{day}.json").write_text(json.dumps(rv))

items, skipped = P.candidates(day)
assert [i["slot"] for i in items] == [1, 2, 3], items
assert any("slot 4" in s and "needs_review" in s for s in skipped)
assert any("slot 5" in s and "não bate" in s for s in skipped)

rep = []
P.cmd_run(day, rep)
posts = P.load_posts()
yt = [p for p in posts if p["platform"] == "youtube"]
tt = [p for p in posts if p["platform"] == "tiktok"]
assert len(yt) == 3 and all(p["state"] == "scheduled" for p in yt), yt
assert len(tt) == 3, tt
times = sorted(P._dt(p["publish_at_utc"]) for p in yt)
assert all((b - a).total_seconds() >= C.MIN_GAP_MIN * 60 for a, b in zip(times, times[1:]))
P.cmd_run(day, rep)                      # rodar de novo não posta duas vezes
assert len(P.load_posts()) == 6
# reprovado depois de agendado: sai do agendamento e a vaga reabre para o vídeo refeito
P.cmd_pull(day, 2, "test", rep)
pp = {p["key"]: p for p in P.load_posts()}
assert pp[f"{day}/slot-2/youtube"]["state"] == "pulled", pp[f"{day}/slot-2/youtube"]
(C.VIDEOS_DIR / day / "slot-2.mp4").write_bytes(os.urandom(2048))        # refeito
qa["items"][1]["sha256"] = P.sha256(C.VIDEOS_DIR / day / "slot-2.mp4")
(P.QA_DIR / f"{day}.json").write_text(json.dumps(qa))
rv["items"][1]["verdict_sha256"] = qa["items"][1]["sha256"]
(P.REVIEW_DIR / f"{day}.json").write_text(json.dumps(rv))
P.cmd_run(day, rep, slots={2})
pp = {p["key"]: p for p in P.load_posts()}
assert pp[f"{day}/slot-2/youtube"]["state"] == "scheduled" and pp[f"{day}/slot-2/youtube"]["sha256"] == qa["items"][1]["sha256"]
print("\n".join(rep))
print("ok")
shutil.rmtree(tmp)
