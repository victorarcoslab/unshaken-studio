"""Lê a entrega do Narrador (manifest.json do dia) e junta com o roteiro do Roteirista."""
from __future__ import annotations
import json
from pathlib import Path
import config as C


def load_day(date: str, narration_dir: Path | None = None) -> tuple[Path, dict, dict]:
    ndir = (narration_dir or C.NARRATION_DIR) / date
    manifest = json.loads((ndir / "manifest.json").read_text())
    sfile = Path(manifest.get("scripts_file") or (C.SCRIPTS_DIR / f"{date}.json"))
    if not sfile.is_absolute():
        sfile = (ndir / sfile).resolve()
    scripts = json.loads(sfile.read_text()) if sfile.exists() else {"scripts": []}
    return ndir, manifest, scripts


def find_script(scripts: dict, slot: int, title: str) -> dict:
    for s in scripts.get("scripts", []):
        if s.get("slot") == slot or s.get("title") == title:
            return s
    return {}


def words_from_item(item: dict, ndir: Path) -> list[dict]:
    """Usa as palavras já prontas do Narrador; se faltarem, converte o alinhamento cru por caractere."""
    if item.get("words"):
        return item["words"]
    al = json.loads((ndir / item["alignment"]).read_text())
    al = al.get("normalized_alignment") or al.get("alignment") or al
    chars, st, en = al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]
    words, cur, s, e = [], "", None, None
    for ch, a, b in zip(chars, st, en):
        if ch.isspace():
            if cur:
                words.append({"text": cur, "start": s, "end": e}); cur = ""
            continue
        if not cur:
            s = a
        cur += ch; e = b
    if cur:
        words.append({"text": cur, "start": s, "end": e})
    for i, w in enumerate(words):
        w["i"] = i; w["clean"] = w["text"].strip(".,!?;:\"'()—–"); w["beat"] = 0
    return words
