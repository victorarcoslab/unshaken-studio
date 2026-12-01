"""Legendas dinâmicas no estilo da referência: 1-2 palavras por vez, centralizadas a ~70% da altura,
branco pesado com contorno preto e sombra macia. Seguem a fala exatamente (tempos da ElevenLabs).

"Dinâmicas sem parecer forçadas": a entrada é um leve crescimento de 94% para 100% em 90 ms,
sem quique, sem emoji, sem cor em toda palavra. Só números e palavras-chave do roteiro ganham amarelo.
"""
from __future__ import annotations
import re
import config as C

# Palavras que não devem ficar sozinhas no fim de um bloco (soam cortadas)
GLUE_NEXT = {"a", "an", "the", "to", "of", "in", "on", "at", "for", "and", "but", "or", "his", "her", "my",
             "your", "our", "their", "its", "is", "was", "be", "with", "from", "by", "this", "that", "i", "he",
             "she", "we", "they", "you", "it", "so", "if", "as", "not", "no", "just", "then"}
NUMBER = re.compile(r"[\d$%€£]|^(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|"
                    r"fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion|half|double|triple)", re.I)
STRONG_PUNCT = re.compile(r"[.!?…]$|\.\.\.$")
SOFT_PUNCT = re.compile(r"[,;:—–]$")


def chunk_words(words: list[dict], beats: list[dict] | None = None) -> list[dict]:
    """Agrupa palavras em blocos de 1-2 palavras, quebrando em pontuação, pausa e troca de beat."""
    keywords = set()
    for b in beats or []:
        for t in (b.get("on_screen_text") or "").split():
            t = t.strip(".,!?'\"").lower()
            if len(t) > 3:
                keywords.add(t)
    chunks, cur = [], []

    def flush():
        if cur:
            chunks.append(cur.copy()); cur.clear()

    for i, w in enumerate(words):
        nxt = words[i + 1] if i + 1 < len(words) else None
        cur.append(w)
        text = " ".join(x["text"] for x in cur)
        if nxt is None:
            flush(); break
        pause = nxt["start"] - w["end"]
        beat_change = nxt.get("beat") != w.get("beat")
        too_long = len(cur) >= C.CAPTION_MAX_WORDS or len(text + " " + nxt["text"]) > C.CAPTION_MAX_CHARS
        ends_glue = w["clean"].lower() in GLUE_NEXT
        if STRONG_PUNCT.search(w["text"]) or SOFT_PUNCT.search(w["text"]) or pause > 0.25 or beat_change:
            flush()
        elif too_long and not (ends_glue and len(cur) == 1):
            flush()
        elif len(cur) >= C.CAPTION_MAX_WORDS + 1:
            flush()
    out = []
    for c in chunks:
        emph = [w["i"] for w in c if NUMBER.search(w["clean"]) or w["clean"].lower() in keywords]
        out.append({"words": c, "start": c[0]["start"], "end": c[-1]["end"], "emphasis": emph})
    # tempos de exibição: entra quando a 1a palavra começa; fica até o próximo bloco se a pausa for curta
    for a, b in zip(out, out[1:]):
        gap = b["start"] - a["end"]
        a["end"] = b["start"] if gap < C.CAPTION_GAP_HOLD else a["end"] + 0.12
    if out:
        out[-1]["end"] += 0.25
    for c in out:
        c["end"] = max(c["end"], c["start"] + C.CAPTION_MIN_SEC)
    return out


def _ts(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("{", "(").replace("}", ")")


def to_ass(chunks: list[dict]) -> str:
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {C.WIDTH}
PlayResY: {C.HEIGHT}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{C.CAPTION_FONT_NAME},{C.CAPTION_SIZE},&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,0,0,0,0,100,100,0,0,1,{C.CAPTION_OUTLINE},{C.CAPTION_SHADOW},5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    pop = C.CAPTION_POP_MS
    for c in chunks:
        parts = []
        for w in c["words"]:
            t = _esc(w["text"])
            parts.append(f"{{\\c{C.CAPTION_EMPHASIS_COLOR}}}{t}{{\\c&H00FFFFFF&}}" if w["i"] in c["emphasis"] else t)
        tag = f"{{\\pos({C.WIDTH // 2},{C.CAPTION_Y})\\fscx94\\fscy94\\t(0,{pop},\\fscx100\\fscy100)\\blur0.6}}"
        lines.append(f"Dialogue: 0,{_ts(c['start'])},{_ts(c['end'])},Cap,,0,0,0,,{tag}{' '.join(parts)}")
    return head + "\n".join(lines) + "\n"
