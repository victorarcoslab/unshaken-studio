"""Linha automática do motor 2D, de ponta a ponta, sem Claude:

    python motor2d/linha.py [--tema "..."] [--sem-gerar]

gerar.py (Gemini: roteiro + cenas + checagem de fatos) -> voz.py (Kokoro) -> palavras.py (Whisper, tempos das palavras)
-> capture check -> mix -> folha de quadros -> QA visual do Gemini -> vídeo. Saída em motor2d/saida/.
Duração alvo: canal.json "alvo_s" (padrão 69 s, mais ou menos 4 s; ajusta a velocidade da voz se sair disso).
"""
from __future__ import annotations
import argparse, json, os, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = os.environ.get("MOTOR2D_PY", sys.executable)
sys.path.insert(0, str(HERE))
ALVO = float(os.environ.get("MOTOR2D_ALVO") or json.loads((HERE / "canal.json").read_text()).get("alvo_s", 69))

QA = """You are the quality reviewer of a 9:16 flat 2D cartoon short. This is a contact sheet: one frame every second,
time-stamped, left to right, top to bottom; captions are the big white/yellow words. Narration lines:
{lines}
Flag only REAL problems a viewer would notice: an empty or broken frame (outside the final fade to black), a caption
that is misspelled or covers the main object, an object cut off badly, a picture that clearly contradicts its narration.
Answer ONLY JSON: {{"ok": true|false, "problems": ["time: problem"]}}"""


def run(*cmd, **kw):
    print("$", " ".join(map(str, cmd)), flush=True)
    r = subprocess.run(list(map(str, cmd)), cwd=HERE, text=True, capture_output=True, **kw)
    print(r.stdout[-1500:], r.stderr[-1500:], flush=True)
    if r.returncode:
        raise SystemExit(f"falhou: {cmd[0]} {cmd[1] if len(cmd) > 1 else ''}")
    return r.stdout


def voice():
    s = json.loads((HERE / "script.json").read_text())
    for _ in range(3):
        run(PY, "voz.py", ".")
        dur = json.loads((HERE / "data/lines.json").read_text())["duration"]
        if ALVO - 4 <= dur <= ALVO + 4:
            return dur
        s["speed"] = round(min(1.25, max(0.92, s["speed"] * dur / ALVO)), 3)
        (HERE / "script.json").write_text(json.dumps(s, indent=1, ensure_ascii=False))
        print(f"duração {dur:.1f}s -> velocidade {s['speed']}", flush=True)
    return dur


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tema", default=""); ap.add_argument("--sem-gerar", action="store_true")
    ap.add_argument("--publicar", action="store_true")
    a = ap.parse_args()
    from llm import ask_json
    for f in ("data", "review", "renders"):
        if f != "data" or not a.sem_gerar:
            shutil.rmtree(HERE / f, ignore_errors=True)
        (HERE / f).mkdir(exist_ok=True)
    qa = {"ok": None, "problems": []}
    for rodada in range(2):
        if not a.sem_gerar:
            run(PY, "gerar.py", *(["--tema", a.tema] if a.tema else []))
        dur = voice()
        run(PY, "palavras.py", ".")
        run("node", "tools/capture.mjs", "check")
        run("node", "tools/capture.mjs", "cues")
        run(PY, "tools/mix.py", ".")
        run("node", "tools/capture.mjs", "sheet", "review/all.jpg", "1", "12")
        s = json.loads((HERE / "script.json").read_text())
        try:
            qa = ask_json("You review cartoon video frames.", QA.format(lines="\n".join(f"{i}. {l['text']}" for i, l in enumerate(s["lines"]))),
                          images=[str(HERE / "review/all.jpg")], temperature=0.1)
        except Exception as e:                       # QA indisponível não derruba a linha; fica registrado
            qa = {"ok": None, "problems": [f"QA visual indisponível: {e}"[:300]]}
        if isinstance(qa, list):                     # o Gemini às vezes devolve [{...}]: antes derrubava a rodada já renderizada
            qa = next((x for x in qa if isinstance(x, dict)), {})
        if not isinstance(qa, dict):
            qa = {"ok": None, "problems": [str(qa)[:300]]}
        print("QA:", json.dumps(qa, ensure_ascii=False), flush=True)
        if qa.get("ok") is not False or a.sem_gerar:
            break
        print("QA reprovou: novo roteiro", flush=True)
    run("node", "tools/capture.mjs", "video", "renders/short.mp4")
    out = HERE / "saida"; out.mkdir(exist_ok=True)
    s = json.loads((HERE / "script.json").read_text())
    slug = "".join(c if c.isalnum() else "-" for c in s.get("topic") or s["title"]).strip("-").lower()[:40] or "short"
    shutil.copy(HERE / "renders/short.mp4", out / f"{slug}.mp4")
    shutil.copy(HERE / "review/all.jpg", out / f"{slug}.folha.jpg")
    meta = out / f"{slug}.json"
    meta.write_text(json.dumps({**s, "duracao": dur, "qa_visual": qa}, indent=1, ensure_ascii=False))
    print(f"PRONTO: saida/{slug}.mp4 ({dur:.1f}s)")
    feitos_f = HERE / "feitos.json"
    feitos = json.loads(feitos_f.read_text()) if feitos_f.exists() else []
    feitos.append(f"{s.get('topic', '')}: {s['title']}")
    feitos_f.write_text(json.dumps(feitos[-300:], indent=0, ensure_ascii=False))
    lig = json.loads((HERE / "ligado.json").read_text()) if (HERE / "ligado.json").exists() else {}
    if a.publicar and lig.get("publicar"):
        if qa.get("ok") is False:
            print("QA visual reprovou nas duas rodadas; publica a segunda (problemas registrados)", flush=True)
        import publicar
        vid = publicar.main(str(out / f"{slug}.mp4"), str(meta))
        tt = ""
        if lig.get("tiktok", True):
            try:  # TikTok via Zernio; erro aqui nunca derruba o YouTube
                import tiktok
                tt = tiktok.main(str(out / f"{slug}.mp4"), str(meta))
            except BaseException as e:  # SystemExit incluso
                print(f"::warning::TikTok não agendado: {e}", flush=True)
        hist = HERE / "publicados.jsonl"
        with hist.open("a") as f:
            f.write(json.dumps({"id": vid, "title": s["title"], "topic": s.get("topic", ""), "tiktok": tt,
                                "dur": round(dur, 1), "gancho": " ".join(x["text"] for x in s["lines"][:3])},
                               ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
