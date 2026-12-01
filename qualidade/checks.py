"""Checagens automáticas de um slot. Cada checagem devolve um dict:
{"name", "ok", "severity": "fail"|"warn", "detail", "agent", "fix"}
agent = quem corrige; fix = tipo de refação (ver FIXES em qa.py)."""
from __future__ import annotations
import difflib
import hashlib
import json
import re
from pathlib import Path

import config as C
import media


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9$%]+", " ", (s or "").lower()).strip()


def words(s: str) -> list[str]:
    return norm(s).split()


def ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, words(a), words(b), autojunk=False).ratio()


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def rel_tail(p: str) -> str:
    """'/mnt/project-files/agentes/x/y' e '/mnt/project-files/estoico/x/y' -> 'x/y'."""
    p = str(p or "")
    return p.split("estoico/", 1)[1] if "estoico/" in p else (p.split("agentes/", 1)[1] if "agentes/" in p else p)


def load_json(p: Path):
    try:
        return json.loads(p.read_text())
    except Exception:  # noqa: BLE001
        return None


class Ctx:
    """Tudo o que se sabe do slot, lido dos arquivos de cada agente."""

    def __init__(self, day: str, slot: int):
        self.day, self.slot = day, slot
        sf = load_json(C.SCRIPTS_DIR / f"{day}.json") or {}
        self.script = next((s for s in sf.get("scripts", []) if int(s.get("slot", 0)) == slot), None)
        self.nman_path = C.NARRATION_DIR / day / "manifest.json"
        self.nman = load_json(self.nman_path) or {}
        self.narr = next((i for i in self.nman.get("items", []) if int(i.get("slot", 0)) == slot), None)
        self.vdir = C.VIDEOS_DIR / day
        self.vman = load_json(self.vdir / "manifest.json") or {}
        self.vitem = next((i for i in self.vman.get("items", []) if int(i.get("slot", 0)) == slot), None)
        self.vjson = load_json(self.vdir / f"slot-{slot}.json") or self.vitem or {}
        self.plan = load_json(self.vdir / f"slot-{slot}.plan.json")
        sd = load_json(C.SEO_DIR / f"{day}.json") or {}
        self.seo = next((i for i in sd.get("items", []) if int(i.get("slot", 0)) == slot), None)
        self.mp4 = self.vdir / ((self.vitem or {}).get("video") or f"slot-{slot}.mp4")
        self.ass = self.vdir / ((self.vitem or {}).get("subtitles") or f"slot-{slot}.ass")
        self.narr_audio = (C.NARRATION_DIR / day / self.narr["audio"]) if self.narr and self.narr.get("audio") else None
        self.script_text = ""
        if self.script:
            self.script_text = self.script.get("full_voiceover") or " ".join(
                b.get("voiceover", "") for b in self.script.get("beats", []))
        self.narr_words = (self.narr or {}).get("words") or []
        self.narr_text = " ".join(w.get("text", "") for w in self.narr_words)
        self.probe = None
        self.voice = None


def plan_ready(c: "Ctx") -> bool:
    """O slot-N.plan.json já é do roteiro/narração de hoje e está com todas as cenas preenchidas?"""
    p = c.plan or {}
    shots = p.get("shots") or []
    if not shots or not c.script or norm(p.get("title")) != norm(c.script.get("title")):
        return False
    if not all((s.get("scene") or "").strip() for s in shots):
        return False
    if c.day >= NEW_STYLE_FROM and not all(isinstance(s.get("anim"), dict) for s in shots):
        return False                       # padrão novo: o plano precisa da spec animada de cada tomada
    return ratio(" ".join(s.get("words", "") for s in shots), c.narr_text) >= 0.95


def R(name, ok, detail="", agent="video_creator", fix="rerender", severity="fail") -> dict:
    return {"name": name, "ok": bool(ok), "severity": severity, "detail": detail, "agent": agent,
            "fix": None if ok else fix}


# ------------------------------------------------------------------ entradas (roteiro, narração)
def check_inputs(c: Ctx) -> list[dict]:
    out = []
    if not c.script:
        return [R("roteiro existe", False, f"sem roteiro do slot {c.slot} em roteirista/data/scripts/{c.day}.json",
                  "scriptwriter", "script")]
    out.append(R("roteiro pronto", c.script.get("status") == "ready",
                 f"status do roteiro: {c.script.get('status')} {c.script.get('review_notes') or ''}",
                 "scriptwriter", "script"))
    if not c.narr:
        out.append(R("narração existe", False, "sem narração deste slot no manifest de hoje", "narrator", "narration"))
        return out
    out.append(R("narração de produção", not c.nman.get("mock") and c.narr.get("status") == "ready",
                 f"mock={c.nman.get('mock')} status={c.narr.get('status')}", "narrator", "narration"))
    r = ratio(c.narr_text, c.script_text)
    out.append(R("narração = texto do roteiro", r >= C.SCRIPT_TEXT_RATIO,
                 f"semelhança {r:.2f} (mín. {C.SCRIPT_TEXT_RATIO})", "narrator", "narration"))
    out.append(R("título roteiro = narração", norm(c.narr.get("title")) == norm(c.script.get("title")),
                 f"roteiro '{c.script.get('title')}' x narração '{c.narr.get('title')}'", "narrator", "narration"))
    return out


# ------------------------------------------------------------------ arquivo e formato
def check_file(c: Ctx) -> list[dict]:
    if not c.vitem:
        return [R("vídeo renderizado", False, "slot ausente do manifest do Criador de Vídeos", fix="replan")]
    if not c.mp4.exists():
        return [R("vídeo renderizado", False, f"{c.mp4.name} não existe", fix="replan")]
    out = []
    try:
        c.probe = media.probe(c.mp4)
    except Exception as e:  # noqa: BLE001
        return [R("arquivo abre", False, f"ffprobe: {e}")]
    v = next((s for s in c.probe["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in c.probe["streams"] if s["codec_type"] == "audio"), None)
    dur = float(c.probe["format"].get("duration", 0))
    c.duration = dur
    agent = "scriptwriter" if c.narr and not (C.MIN_SEC - 1.5 <= float(c.narr.get("duration_sec") or 0) <= C.MAX_SEC) \
        else "video_creator"
    out.append(R("duração 60-90 s", C.MIN_SEC <= dur <= C.MAX_SEC, f"{dur:.2f} s", agent,
                 "script" if agent == "scriptwriter" else "rerender"))
    if not v:
        out.append(R("tem vídeo", False, "sem trilha de vídeo"))
    else:
        out.append(R("1080x1920", (v.get("width"), v.get("height")) == (C.WIDTH, C.HEIGHT),
                     f"{v.get('width')}x{v.get('height')}"))
        num, den = (v.get("avg_frame_rate") or "0/1").split("/")
        fps = float(num) / float(den or 1) if float(den or 1) else 0
        out.append(R("fps", C.FPS_RANGE[0] <= fps <= C.FPS_RANGE[1], f"{fps:.2f}"))
        out.append(R("codec H.264 yuv420p", v.get("codec_name") == "h264" and v.get("pix_fmt") == "yuv420p",
                     f"{v.get('codec_name')} {v.get('pix_fmt')}"))
    out.append(R("tem áudio AAC", bool(a) and a.get("codec_name") == "aac",
                 f"{a.get('codec_name') if a else 'sem áudio'}"))
    mb = c.mp4.stat().st_size / 1e6
    out.append(R("tamanho do arquivo", mb <= C.MAX_FILE_MB, f"{mb:.1f} MB"))
    return out


# ------------------------------------------------------------------ o incidente de 27/11: vídeo com áudio errado
def check_freshness(c: Ctx) -> list[dict]:
    out = []
    if not c.vitem or not c.mp4.exists():
        return out
    t_ok = norm((c.vitem or {}).get("title")) == norm((c.script or {}).get("title"))
    out.append(R("título do vídeo = roteiro de hoje", t_ok,
                 f"vídeo '{c.vitem.get('title')}' x roteiro '{(c.script or {}).get('title')}'", fix="replan"))
    nm = rel_tail(c.vman.get("narration_manifest", ""))
    expect = f"narrador/data/audio/{c.day}/manifest.json"
    out.append(R("vídeo usou a narração de hoje", nm == expect and not c.vman.get("mock")
                 and "/test/" not in nm and "demo" not in nm,
                 f"narration_manifest={nm or '?'} mock={c.vman.get('mock')}", fix="replan"))
    if c.narr_audio and c.narr_audio.exists():
        newer = c.mp4.stat().st_mtime + 1 >= c.narr_audio.stat().st_mtime
        out.append(R("vídeo mais novo que a narração", newer,
                     "a narração foi refeita depois do render: o vídeo está velho", fix="replan"))
    if c.plan is not None:
        shot_text = [s.get("text", "") for s in c.vjson.get("shot_list", [])]
        plan_text = [s.get("words", "") for s in c.plan.get("shots", [])]
        same = len(shot_text) == len(plan_text) and all(ratio(a, b) >= 0.9 for a, b in zip(shot_text, plan_text))
        same = same and norm(c.plan.get("title")) == norm((c.script or {}).get("title"))
        out.append(R("vídeo segue o plano de cenas atual", same,
                     f"plano '{c.plan.get('title')}' ({len(plan_text)} tomadas) x vídeo ({len(shot_text)} tomadas)",
                     fix="replan"))
    return out


def check_voice(c: Ctx) -> list[dict]:
    """Compara a assinatura acústica da voz dentro do MP4 com o MP3 do Narrador de hoje."""
    if not (c.mp4.exists() and c.narr_audio and c.narr_audio.exists()):
        return []
    try:
        va = media.decode_audio(c.mp4)
        na = media.decode_audio(c.narr_audio)
    except Exception as e:  # noqa: BLE001
        return [R("áudio decodifica", False, str(e)[:200])]
    m = media.match_narration(va, na)
    c.voice = m
    wins = [w["corr"] for w in m["windows"]]
    frac = sum(1 for x in wins if x >= C.VOICE_MATCH_WINDOW) / max(1, len(wins))
    ok = m["median"] >= C.VOICE_MATCH_MEDIAN and frac >= C.VOICE_MATCH_WINDOWS_OK
    bad = [w["t"] for w in m["windows"] if w["corr"] < C.VOICE_MATCH_WINDOW]
    out = [R("voz do vídeo = narração do roteiro de hoje", ok,
             f"correlação mediana {m['median']:.2f} (mín. {C.VOICE_MATCH_MEDIAN}), {frac:.0%} das janelas batem"
             + (f"; não bate em {bad[:8]} s" if bad and ok else ""), fix="replan")]
    if ok:
        out.append(R("voz começa no lugar certo", abs(m["offset"]) <= C.VOICE_OFFSET_MAX,
                     f"deslocamento {m['offset']:+.2f} s"))
        # silêncio inesperado no meio da fala (trilha sumiu, corte de áudio)
        import numpy as np
        hop = int(media.SR * 0.1)
        rms = np.sqrt(np.add.reduceat(va[: len(va) // hop * hop] ** 2, np.arange(0, len(va) // hop * hop, hop)) / hop)
        end = min(len(rms), int(((c.narr or {}).get("speech_end") or c.duration) * 10))
        silent = rms[:end] < 10 ** (-50 / 20)
        run_max = cur = 0
        for s in silent:
            cur = cur + 1 if s else 0
            run_max = max(run_max, cur)
        out.append(R("sem buraco de silêncio na fala", run_max <= 12, f"maior silêncio {run_max / 10:.1f} s"))
    return out


# ------------------------------------------------------------------ legendas
ASS_RE = re.compile(r"^Dialogue:\s*\d+,(\d+):(\d+):(\d+\.\d+),(\d+):(\d+):(\d+\.\d+),([^,]*),[^,]*,\d+,\d+,\d+,[^,]*,(.*)$")


def parse_ass(p: Path) -> list[dict]:
    out = []
    for line in p.read_text(errors="ignore").splitlines():
        m = ASS_RE.match(line)
        if not m:
            continue
        h1, m1, s1, h2, m2, s2, style, text = m.groups()
        pos = re.search(r"\\pos\(([\d.]+),([\d.]+)\)", text)
        clean = re.sub(r"\{[^}]*\}", "", text).replace("\\N", " ").replace("\\n", " ")
        out.append({"start": int(h1) * 3600 + int(m1) * 60 + float(s1), "end": int(h2) * 3600 + int(m2) * 60 + float(s2),
                    "style": style, "text": clean.strip(), "pos": (float(pos.group(1)), float(pos.group(2))) if pos else None})
    return out


def check_captions(c: Ctx) -> list[dict]:
    if not c.mp4.exists():
        return []
    if not c.ass.exists():
        return [R("legendas existem", False, f"{c.ass.name} não existe")]
    caps = [x for x in parse_ass(c.ass) if x["text"]]
    if not caps:
        return [R("legendas existem", False, "arquivo ASS sem falas")]
    out = []
    # a palavra legendada x a palavra falada (tempos do Narrador, deslocados pelo offset medido da voz)
    off = (c.voice or {}).get("offset", 0.0) if c.voice and c.voice.get("median", 0) >= C.VOICE_MATCH_MEDIAN else 0.0
    cap_tokens, cap_start = [], []
    for x in caps:
        for t in words(x["text"]):
            cap_tokens.append(t)
            cap_start.append(x["start"])
    narr_tokens, narr_start, first_of_chunk = [], [], []
    for w in c.narr_words:
        for t in words(w.get("text", "")):
            narr_tokens.append(t)
            narr_start.append(float(w.get("start", 0)) + off)
    if not narr_tokens:
        return [R("legendas x narração", False, "narração sem tempos de palavra", "narrator", "narration")]
    sm = difflib.SequenceMatcher(None, narr_tokens, cap_tokens, autojunk=False)
    matched = sum(b.size for b in sm.get_matching_blocks())
    cov = matched / len(narr_tokens)
    out.append(R("legendas = texto falado", cov >= C.CAPTION_COVERAGE,
                 f"{cov:.0%} das palavras faladas aparecem nas legendas (mín. {C.CAPTION_COVERAGE:.0%})", fix="replan"))
    # erro de sincronia: só no começo de cada bloco (a 1ª palavra do bloco aparece quando é falada)
    errs = []
    starts = {}
    for i, x in enumerate(caps):
        starts.setdefault(round(x["start"], 3), i)
    idx_of_block_start = set()
    k = 0
    for x in caps:
        n = len(words(x["text"]))
        if n:
            idx_of_block_start.add(k)
        k += n
    for b in sm.get_matching_blocks():
        for j in range(b.size):
            ci, ni = b.b + j, b.a + j
            if ci in idx_of_block_start:
                errs.append(cap_start[ci] - narr_start[ni])
    if errs:
        ae = sorted(abs(e) for e in errs)
        med, p95 = ae[len(ae) // 2], ae[min(len(ae) - 1, int(len(ae) * 0.95))]
        out.append(R("legenda sincronizada com a voz", med <= C.CAPTION_MEDIAN_ERR and p95 <= C.CAPTION_MAX_ERR,
                     f"erro mediano {med * 1000:.0f} ms, p95 {p95 * 1000:.0f} ms"))
    over = sum(1 for a, b in zip(caps, caps[1:]) if b["start"] < a["end"] - 0.02 and a["style"] == b["style"])
    out.append(R("legendas não se sobrepõem", over == 0, f"{over} sobreposições", severity="warn"))
    short = sum(1 for x in caps if x["end"] - x["start"] < 0.15)
    out.append(R("legendas legíveis (≥0,15 s)", short <= 2, f"{short} legendas piscam rápido demais", severity="warn"))
    long_ = max(len(x["text"]) for x in caps)
    out.append(R("blocos curtos (1-3 palavras)", long_ <= 26, f"maior bloco: {long_} caracteres", severity="warn"))
    ys = [x["pos"][1] / C.HEIGHT for x in caps if x["pos"]]
    if ys:
        ok = all(C.CAPTION_Y_RANGE[0] <= y <= C.CAPTION_Y_RANGE[1] for y in ys)
        out.append(R("legenda na zona segura", ok, f"altura {min(ys):.0%}-{max(ys):.0%} do quadro "
                     f"(zona {C.CAPTION_Y_RANGE[0]:.0%}-{C.CAPTION_Y_RANGE[1]:.0%}, fora da interface do app)"))
    return out


# ------------------------------------------------------------------ áudio e imagem
def check_signal(c: Ctx) -> list[dict]:
    if not c.mp4.exists() or not c.probe:
        return []
    out = []
    ld = media.loudness(c.mp4)
    lu, tp = ld.get("lufs"), ld.get("true_peak")
    out.append(R("volume (-14 LUFS)", lu is not None and abs(lu - C.LUFS_TARGET) <= C.LUFS_TOL,
                 f"{lu} LUFS (alvo {C.LUFS_TARGET}±{C.LUFS_TOL})"))
    out.append(R("sem estouro (pico)", tp is not None and tp <= C.TRUE_PEAK_MAX, f"pico {tp} dBTP"))
    sc = media.video_scan(c.mp4)
    dur = c.duration
    black = [(a, b) for a, b in sc["black"] if b - a > C.BLACK_MAX_SEC and a < dur - 0.5]
    out.append(R("sem tela preta", not black, f"preto em {[(round(a, 1), round(b, 1)) for a, b in black]}"))
    fr = [(a, b if b is not None else dur) for a, b in sc["freezes"]]
    fr = [(a, b) for a, b in fr if b - a > C.FREEZE_MAX_SEC and a < dur - 1.0]
    out.append(R("sem imagem congelada", not fr, f"parado em {[(round(a, 1), round(b, 1)) for a, b in fr]}"))
    out.append(R("sem quadro corrompido", not sc["decode_errors"] and sc["returncode"] == 0,
                 "; ".join(sc["decode_errors"][:3])))
    return out


def check_black_spots(c: Ctx) -> list[dict]:
    """"Mancha preta" do Blender (28/11): bloco de preto puro dentro da cena. Olha o meio de cada tomada."""
    if not c.mp4.exists():
        return []
    import io
    import importlib.util
    import subprocess
    from PIL import Image
    spec = importlib.util.spec_from_file_location("blackspot", C.AGENTES / "criador-de-videos" / "blackspot.py")
    bs = importlib.util.module_from_spec(spec); spec.loader.exec_module(bs)
    shots = c.vjson.get("shot_list") or []
    times = [((s.get("index")), (float(s["start"]) + float(s["end"])) / 2) for s in shots if s.get("start") is not None]
    if not times:
        times = [(None, t) for t in range(1, int(c.duration or 60), 2)]
    bad = []
    for idx, t in times:
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(c.mp4), "-frames:v", "1",
                            "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, timeout=60)
        if not r.stdout:
            continue
        f = bs.largest_black_blob(Image.open(io.BytesIO(r.stdout)))
        if f > bs.LIMIT:
            bad.append(f"tomada {idx} ({f:.1%})" if idx is not None else f"{t:.0f}s ({f:.1%})")
    return [R("sem mancha preta nas cenas", not bad,
              ("mancha preta (objetos sobrepostos no Blender) em " + ", ".join(bad)) if bad else "")]


def check_placeholder(c: Ctx) -> list[dict]:
    if not c.vitem:
        return []
    prov = str(c.vitem.get("image_provider") or "").lower()
    shots = c.vjson.get("shot_list", [])
    ph = [s["index"] for s in shots if str(s.get("image", "")).lower() in C.PLACEHOLDER_PROVIDERS]
    ok = prov not in C.PLACEHOLDER_PROVIDERS and not ph
    return [R("cenas finais (sem arte provisória)", ok,
              f"provedor de imagem '{prov}', {len(ph)} tomadas provisórias", fix="blocked_images")]


# ------------------------------------------------------------------ SEO
def check_seo(c: Ctx) -> list[dict]:
    s = c.seo
    if not s:
        return [R("SEO existe", False, f"sem pacote do slot {c.slot} em rei-do-seo/data/seo/{c.day}.json", "seo", "seo")]
    out = [R("SEO pronto", s.get("status") == "ready" and not s.get("review_notes"),
             f"status {s.get('status')} {s.get('review_notes') or ''}", "seo", "seo")]
    vf = s.get("video_file", "")
    last2 = lambda p: Path(p).parts[-2:]  # noqa: E731  (pasta do dia + nome do arquivo)
    out.append(R("SEO aponta para este vídeo", not vf or last2(vf) == last2(c.mp4), f"video_file={rel_tail(vf)}",
                 "seo", "seo"))
    # o SEO responde pelo roteiro; vídeo x roteiro é cobrado do Criador de Vídeos em check_freshness
    out.append(R("SEO é do roteiro de hoje",
                 norm(s.get("video_title_from_script")) == norm((c.script or {}).get("title")),
                 f"SEO '{s.get('video_title_from_script')}' x roteiro '{(c.script or {}).get('title')}'", "seo", "seo"))
    sd = float(s.get("duration_sec") or 0)
    if sd and getattr(c, "duration", None):
        out.append(R("SEO feito sobre o render atual", abs(sd - c.duration) <= 1.0,
                     f"SEO {sd:.1f}s x vídeo {c.duration:.1f}s", "seo", "seo"))
    yt, tt = s.get("youtube", {}), s.get("tiktok", {})
    out.append(R("título YouTube ≤100", 0 < len(yt.get("title", "")) <= 100, f"{len(yt.get('title', ''))} caracteres",
                 "seo", "seo"))
    out.append(R("legenda TikTok ≤2200", 0 < len(tt.get("caption", "")) <= 2200, f"{len(tt.get('caption', ''))} caracteres",
                 "seo", "seo"))
    for where, txt in (("descrição YouTube", yt.get("description", "")), ("legenda TikTok", tt.get("caption", ""))):
        out.append(R(f"aviso legal na {where}", any(d in txt.lower() for d in C.DISCLAIMERS),
                     "falta 'For education and entertainment only.'", "seo", "seo"))
    spoken = norm(c.narr_text or c.script_text)
    miss = [cl.get("claim") for cl in s.get("claims", [])
            if norm(cl.get("evidence")) and norm(cl.get("evidence")) not in spoken
            and not _fuzzy_in(cl.get("evidence"), spoken)]
    out.append(R("promessas do SEO estão no vídeo", not miss, f"sem prova na fala: {miss}", "seo", "seo"))
    kw = norm(s.get("primary_keyword"))
    out.append(R("palavra-chave aparece na fala", not kw or kw in spoken, f"'{s.get('primary_keyword')}'", "seo", "seo",
                 severity="warn"))
    return out


def _fuzzy_in(needle: str, hay: str) -> bool:
    n = words(needle)
    h = hay.split()
    if not n:
        return True
    L = len(n)
    for i in range(0, max(1, len(h) - L + 1)):
        if difflib.SequenceMatcher(None, n, h[i:i + L], autojunk=False).ratio() >= 0.85:
            return True
    return False


def check_monetization(c: Ctx) -> list[dict]:
    """Channel Auditor (agente 11): regras de monetização YouTube/TikTok (duração > 60 s, aviso legal, palavras que
    limitam anúncios, promessas de dinheiro garantido, hashtags). Bloqueios viram reprovação com ordem de refação."""
    import importlib.util
    f = Path(__file__).resolve().parent.parent / "auditor-do-canal" / "auditor.py"
    if not f.exists():
        return []
    spec = importlib.util.spec_from_file_location("channel_auditor", f)
    mod = importlib.util.module_from_spec(spec)
    import sys as _sys
    _sys.path.insert(0, str(f.parent))
    try:
        spec.loader.exec_module(mod)
        res = mod.qa_results(c.day, c.slot)
    finally:
        _sys.path.remove(str(f.parent))
    return [R(r["name"], False, r["detail"], r["agent"], r["fix"] or "none", r["severity"]) for r in res] or \
        [R("monetização (auditor do canal)", True)]


# ------------------------------------------------------------------ padrão novo (2026-11-29): vídeo animado e explicativo
NEW_STYLE_FROM = "2026-12-03"     # the owner 2026-11-29: "vídeos pouco explicativos, visualmente fracos". 11-30..12-02 já estavam agendados no YouTube (cota de upload não permite trocar).
STATIC_POSES = {"stand", "talk", "hold", None, ""}
_NUM = re.compile(r"\$|\d|%|\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|"
                  r"sixty|seventy|eighty|ninety|hundred|thousand|million|billion|percent|half|double|triple)\b", re.I)


def anim_metrics(shots: list[dict]) -> dict:
    """Métricas do plano animado: gráficos, tomadas paradas, números mostrados, variedade de cenários."""
    n = len(shots) or 1
    graphics = static = num_total = num_shown = 0
    envs = []
    for s in shots:
        a = s.get("anim") or {}
        envs.append(a.get("env"))
        acts = a.get("actors") or []
        g = a.get("graphic")
        moving = any(x.get("to") is not None or x.get("pose") not in STATIC_POSES for x in acts)
        if g:
            graphics += 1
        if not g and not moving and not a.get("fx") and not a.get("props"):
            static += 1
        words = s.get("text") or s.get("words") or ""
        if _NUM.search(words) and not re.fullmatch(r"\W*(one|a|an)\W*", words.strip(), re.I):
            num_total += 1
            labels = " ".join([str(p.get("label", "")) for p in a.get("props") or []] +
                              [str(x.get("label", "")) for x in acts] + [json.dumps(g or {})] +
                              [json.dumps(f) for f in a.get("fx") or [] if isinstance(f, dict)])
            if g or re.search(r"\d|\$|%", labels):
                num_shown += 1
    first = (shots[0].get("anim") or {}) if shots else {}
    hook_ok = bool(first.get("graphic") or first.get("fx") or any(
        x.get("pose") not in STATIC_POSES or x.get("to") is not None for x in first.get("actors") or []))
    return {"shots": len(shots), "graphics": graphics, "static": static, "static_share": static / n,
            "numbers_spoken": num_total, "numbers_shown": num_shown, "envs": len({e for e in envs if e}),
            "hook_ok": hook_ok, "anim_filled": sum(1 for s in shots if s.get("anim"))}


def check_anim_standard(c: Ctx) -> list[dict]:
    if c.day < NEW_STYLE_FROM or c.day in ("demo",) or not c.vitem:
        return []
    out = [R("motor animado 2D (padrão novo)", c.vitem.get("engine") in ("anim2d", "toon", "traco"),
             f"motor {c.vitem.get('engine') or c.vitem.get('image_provider')}: refazer no motor 2D animado "
             "(personagens se mexendo + gráficos explicativos)", fix="rerender")]
    if c.vitem.get("engine") not in ("anim2d", "toon", "traco"):
        return out
    m = anim_metrics(c.vjson.get("shot_list") or [])
    need_g = 1   # canal de histórias: quase não há contas; basta um rótulo/gráfico quando houver número
    out.append(R("explica com gráficos", m["graphics"] >= need_g,
                 f"{m['graphics']} gráficos animados em {m['shots']} tomadas (mín. {need_g}): cada número/conta/comparação "
                 "falado precisa aparecer como counter/equation/bars/compare/checklist/stamp", fix="replan"))
    out.append(R("números falados aparecem na tela", m["numbers_spoken"] == 0 or m["numbers_shown"] >= 0.75 * m["numbers_spoken"],
                 f"{m['numbers_shown']} de {m['numbers_spoken']} tomadas com número falado mostram o número", fix="replan"))
    out.append(R("nada parado (personagens agem)", m["static_share"] <= 0.3,
                 f"{m['static']} de {m['shots']} tomadas sem ação, gráfico ou efeito (máx. 30%)", fix="replan"))
    out.append(R("gancho visual forte (0-2 s)", m["hook_ok"], "a 1a tomada precisa de ação, gráfico ou efeito", fix="replan"))
    out.append(R("variedade de cenários", m["envs"] >= 4, f"{m['envs']} cenários (mín. 4)", fix="replan"))
    return out


ALL = [check_inputs, check_file, check_freshness, check_voice, check_captions, check_signal, check_placeholder, check_seo,
       check_monetization, check_anim_standard]


def run_all(day: str, slot: int) -> tuple[Ctx, list[dict]]:
    c = Ctx(day, slot)
    c.duration = 0.0
    res = []
    for fn in ALL:
        try:
            res += fn(c)
        except Exception as e:  # noqa: BLE001
            res.append(R(fn.__name__, False, f"erro na checagem: {e}", "qa", "none", "warn"))
    return c, res
