"""Teste ponta a ponta sem internet e sem tocar em data/: posts falsos (com curva de retenção) em cima dos
roteiros/SEO/narração reais de 2026-11-27, depois run -> learnings -> brief -> add-insights."""
from __future__ import annotations
import copy
import json
import math
import random
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import settings as S  # noqa: E402

tmp = Path(tempfile.mkdtemp())
S.DATA = tmp; S.POSTS = tmp / "posts.json"; S.METRICS = tmp / "metrics.json"; S.DATASET = tmp / "dataset.json"
S.LEARNINGS = tmp / "learnings.json"; S.INSIGHTS = tmp / "insights.json"; S.REPORTS = tmp / "reports"

import features as F  # noqa: E402
import analyst as AN  # noqa: E402
import collect as COL  # noqa: E402
import learnings as L  # noqa: E402

REAL_DAY = "2026-11-27"
real = {s: F.sources(REAL_DAY, s) for s in range(1, 6)}
assert real[1]["script"], "sem roteiros reais de 2026-11-27 para o teste"
HOOKS = ["contrarian", "shocking_number", "direct_question", "story_cold_open", "pov", "secret_reveal"]
rng = random.Random(11)
fake_src = {}


def fake_sources(day, slot):
    return fake_src[(day, slot)]


F.sources = fake_sources
COL.collect = lambda report: json.loads(S.METRICS.read_text())   # sem internet

posts, metrics = [], {}
start = datetime(2026, 12, 1, tzinfo=timezone.utc)
for d in range(24):
    day = (start + timedelta(days=d)).date().isoformat()
    for slot in range(1, 6):
        src = copy.deepcopy(real[slot])
        hook = rng.choice(HOOKS)
        src["script"]["hook_type"] = hook
        crypto = rng.random() < 0.25
        if crypto:
            src["topic"]["working_title"] = "Bitcoin " + src["topic"].get("working_title", "")
            src["topic"]["summary"] = "crypto"
        fake_src[(day, slot)] = src
        q = (0.5 if hook == "shocking_number" else 0) - (0.5 if crypto else 0) + rng.gauss(0, 0.4)
        dur = float(src["audio"].get("duration_sec") or 70)
        hook_hold = 0.75 + (0.1 if hook == "shocking_number" else 0) + rng.gauss(0, 0.03)
        curve = []
        for i in range(1, 101):
            r = i / 100
            t = r * dur
            w = hook_hold if t <= 3 else hook_hold * math.exp(-(t - 3) / (60 + 40 * q))
            if 20 <= t <= 25:     # todo vídeo perde gente no mesmo trecho: o teste checa se acha
                w *= 0.97 - 0.01 * (t - 20)
            curve.append([r, round(w, 4), 0.5])
        pub = start + timedelta(days=d, hours=15 + slot)
        v24 = math.exp(7 + q)
        key = f"{day}/slot-{slot}/youtube"
        posts.append({"key": key, "date": day, "slot": slot, "platform": "youtube", "state": "published",
                      "platform_id": f"vid{d}{slot}", "publish_at_utc": pub.isoformat(), "local_hour": 10 + slot * 2,
                      "weekday": pub.weekday(), "title": src["seo"].get("youtube", {}).get("title"),
                      "snapshots": [{"age_h": 24.0, "views": int(v24), "likes": int(v24 * 0.04), "comments": 3}]})
        metrics[key] = {"deep": {"totals": {"views": int(v24 * 3), "engagedViews": int(v24 * 3 * (0.6 + 0.05 * q)),
                                            "averageViewPercentage": 70 + 15 * q, "likes": int(v24 * 0.1),
                                            "comments": 5, "shares": 4, "subscribersGained": 6,
                                            "subscribersLost": 1},
                                 "curve": curve, "traffic": {"SHORTS": 900, "YT_SEARCH": 100}}}
S.POSTS.write_text(json.dumps(posts)); S.METRICS.write_text(json.dumps(metrics))
F._json.cache_clear()

AN.cmd_run("2026-12-25")
Lj = json.loads(S.LEARNINGS.read_text())
sw, th = Lj["agents"]["scriptwriter"], Lj["agents"]["trend_hunter"]
print("\n--- scriptwriter prefer", sw["prefer"], "avoid", sw["avoid"])
print("--- trend_hunter avoid", th["avoid"], "weights", th["category_weights"])
assert "shocking_number" in sw["prefer"].get("hook_type", []), "devia achar que shocking_number funciona"
assert "crypto" in th["avoid"].get("topic_category", []), "devia achar que crypto vai mal"
assert th["category_weights"]["crypto"] < 1
assert sw["hook_hold_by_type"]["shocking_number"]["avg"] > sw["hook_hold_by_type"]["pov"]["avg"]
assert any(18 <= m["t"] <= 26 for m in sw["biggest_drop_moments"]), sw["biggest_drop_moments"]
b = L.brief("scriptwriter")
assert "PERFORMANCE LEARNINGS" in b and "shocking_number" in b
print("\n" + b[:1500])

key = posts[0]["key"]
draft = tmp / "ins.json"
draft.write_text(json.dumps({"insights": [{"for": "scriptwriter", "insight": "Viewers leave around second twenty "
                                           "when the setup explains background", "evidence": [key],
                                           "action": "Cut background to one sentence and move the first number earlier",
                                           "confidence": "low"}]}))
AN.cmd_add_insights(str(draft), "2026-12-25")
assert json.loads(S.LEARNINGS.read_text())["agents"]["scriptwriter"]["notes"]
bad = tmp / "bad.json"
bad.write_text(json.dumps({"insights": [{"for": "scriptwriter", "insight": "o vídeo não foi bem porque sim",
                                         "evidence": ["nope"], "action": "x", "confidence": "high"}]}))
try:
    AN.cmd_add_insights(str(bad), "2026-12-25"); raise AssertionError("devia rejeitar")
except SystemExit:
    pass
# sem dados
S.POSTS.write_text("[]"); S.METRICS.write_text("{}")
AN.cmd_run("2026-12-25")
assert json.loads(S.LEARNINGS.read_text())["status"] == "no_data"
print("\nTODOS OS TESTES PASSARAM")
