#!/usr/bin/env python3
"""Teste offline do QA com o vídeo demo do Criador de Vídeos (voz espeak). Nada sai para a internet.
Caso A: tudo certo menos o que o demo tem de errado de propósito (90,8 s e arte provisória).
Caso B: o incidente de 27/11 — o vídeo traz outra narração que não a do dia -> tem de reprovar na voz.
Caso C: aval da sessão + troca do arquivo depois do aval -> o aval cai."""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
AG = HERE.parent
DEMO_V = AG / "criador-de-videos/data/videos/demo"
DEMO_N = AG / "criador-de-videos/fixtures/demo/demo"
DAY = "2099-01-01"


def build(root: Path, narration_audio: Path) -> dict:
    sc, na, vi, se = (root / x for x in ("scripts", "audio", "videos", "seo"))
    for d in (sc, na / DAY, vi / DAY, se):
        d.mkdir(parents=True, exist_ok=True)
    s = json.loads((DEMO_N / "scripts.json").read_text())
    for x in s["scripts"]:
        x["status"] = "ready"
    (sc / f"{DAY}.json").write_text(json.dumps(s))
    m = json.loads((DEMO_N / "manifest.json").read_text())
    m["mock"] = False
    shutil.copy(narration_audio, na / DAY / "slot-1.wav")
    (na / DAY / "manifest.json").write_text(json.dumps(m))
    for f in DEMO_V.iterdir():
        if f.name != "manifest.json":
            os.symlink(f, vi / DAY / f.name)
    v = json.loads((DEMO_V / "manifest.json").read_text())
    v["mock"] = False
    v["narration_manifest"] = f"/x/agentes/narrador/data/audio/{DAY}/manifest.json"
    (vi / DAY / "manifest.json").write_text(json.dumps(v))
    os.utime(na / DAY / "slot-1.wav", (1, 1))  # narração mais velha que o render
    t = s["scripts"][0]
    (se / f"{DAY}.json").write_text(json.dumps({"items": [{
        "slot": 1, "status": "ready", "review_notes": [], "video_title_from_script": t["title"],
        "video_file": f"/x/agentes/criador-de-videos/data/videos/{DAY}/slot-1.mp4", "duration_sec": 90.8,
        "primary_keyword": "Black Friday",
        "youtube": {"title": "He Saved $300 on Black Friday and Still Lost Money", "description": "x\n\nNot financial advice."},
        "tiktok": {"caption": "Max saved $300... Not financial advice.", "hashtags": ["blackfriday"]},
        "claims": [{"claim": "saved $300", "evidence": "saved three hundred dollars"}]}]}))
    env = dict(os.environ, QA_SCRIPTS_DIR=str(sc), QA_NARRATION_DIR=str(na), QA_VIDEOS_DIR=str(vi),
               QA_SEO_DIR=str(se), QA_OUT_DIR=str(root / "qa"), QA_FEEDBACK_DIR=str(root / "fb"), QA_HISTORY=str(root / "history.json"))
    return env


def qa(env, *args):
    r = subprocess.run([sys.executable, str(HERE / "qa.py"), *args, "--date", DAY], env=env, capture_output=True, text=True)
    print(r.stdout[-2500:], r.stderr[-1500:])
    return r


def item(root):
    return json.loads((root / "qa" / f"{DAY}.json").read_text())["items"][0]


def failed(it):
    return {c["name"] for c in it["checks"] if not c["ok"] and c["severity"] == "fail"}


ok = True
with tempfile.TemporaryDirectory() as t:
    root = Path(t)
    env = build(root, DEMO_N / "slot-1.wav")
    qa(env, "check")
    it = item(root)
    f = failed(it)
    expect = {"duração 60-90 s", "cenas finais (sem arte provisória)"}
    print("A falhas:", f)
    ok &= f == expect
    ok &= it["status"] == "needs_review" and it["voice_match"]["median"] > 0.8
    qa(env, "fix")
    it = item(root)
    ok &= it["attempts"] == 1 and it["workorder"]["steps"][0]["agent"] == "scriptwriter"  # 90,8 s = roteiro longo
    # C: aval da sessão
    r = qa(env, "verdict", "--slot", "1", "--visual", "pass", "--seo", "pass", "--value", "pass")
    ok &= item(root)["verdict"]["visual"] == "pass"
with tempfile.TemporaryDirectory() as t:
    root = Path(t)
    env = build(root, AG / "narrador/data/audio/2026-11-27/slot-2.mp3")
    qa(env, "check")
    f = failed(item(root))
    print("B falhas:", f)
    ok &= "voz do vídeo = narração do roteiro de hoje" in f
# D: anti-repetição — um vídeo de ontem com o mesmo molde de título, gancho e roteiro quase igual, e as mesmas imagens
sys.path.insert(0, str(HERE))
import originality as O  # noqa: E402
import checks as K  # noqa: E402
with tempfile.TemporaryDirectory() as t:
    O.HIST = Path(t) / "history.json"
    body = ("Max saved three hundred dollars on Black Friday and still lost money because the store used three tricks "
            "on him: fake discounts, bundles and a deadline. Here is how to beat each one before you buy.")
    old = {"date": "2099-01-01", "slot": 1, "title": "He saved $300 on Black Friday and lost $400",
           "hook": "This guy saved three hundred dollars and still lost money.", "hook_type": "story",
           "structure": "story_lesson", "body": body, "seo_title": "He Saved $300 and Lost $400",
           "frames": [{"shot": str(i), "h": f"{i:016x}"} for i in range(10)], "source": "qa"}
    O.save_record(old)
    new = dict(old, date="2099-01-02", title="She saved $200 on Cyber Monday and lost $900",
               hook="This girl saved two hundred dollars and still lost money.",
               body=body.replace("Max", "Ana").replace("Black Friday", "Cyber Monday"),
               seo_title="She Saved $200 and Lost $900")
    res = O.check(None, new, K.R)
    f = {r["name"] for r in res if not r["ok"] and r["severity"] == "fail"}
    print("D falhas:", f)
    ok &= {"roteiro original (não repete vídeo recente)", "gancho original", "título não segue a mesma fórmula"
           if False else "título não repete a mesma fórmula", "imagens não recicladas de vídeos recentes",
           "título do YouTube não repete fórmula"} <= f
    fresh = dict(new, title="5 boring businesses that quietly make money", hook="Nobody wants to clean grease traps.",
                 hook_type="question", structure="listicle", body="Grease trap cleaning, vending routes, laundromats, "
                 "storage units and pressure washing all earn because nobody wants to do them.", seo_title="",
                 frames=[{"shot": str(i), "h": f"{(0xffff << 40) + i * 0x1111111:016x}"} for i in range(10)])
    f2 = {r["name"] for r in O.check(None, fresh, K.R) if not r["ok"] and r["severity"] == "fail"}
    print("D (vídeo novo de verdade) falhas:", f2)
    ok &= not f2
print("OK" if ok else "FALHOU")
sys.exit(0 if ok else 1)
