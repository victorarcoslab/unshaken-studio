"""Memória do Rei do SEO: títulos, capas e palavras-chave já usados (para nunca repetir)."""
from __future__ import annotations
import json
from datetime import date, timedelta
import config as C


def load() -> list[dict]:
    try:
        return json.loads(C.MEMORY_FILE.read_text())["entries"]
    except Exception:  # noqa: BLE001
        return []


def recent(day: str, exclude_day_slot: tuple[str, int] | None = None) -> list[dict]:
    cut = (date.fromisoformat(day) - timedelta(days=C.MEMORY_DAYS)).isoformat() if day[:4].isdigit() else ""
    return [e for e in load() if e["date"] >= cut and (e["date"], e["slot"]) != exclude_day_slot]


def remember(pkg: dict) -> None:
    entries = [e for e in load() if (e["date"], e["slot"]) != (pkg["date"], pkg["slot"])]
    entries.append({"date": pkg["date"], "slot": pkg["slot"], "yt_title": pkg["youtube"]["title"],
                    "cover_text": pkg["tiktok"]["cover_text"], "primary_keyword": pkg["primary_keyword"],
                    "tt_first_line": pkg["tiktok"]["caption"].split("\n")[0]})
    C.MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    C.MEMORY_FILE.write_text(json.dumps({"entries": entries}, indent=1, ensure_ascii=False))
