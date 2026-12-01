"""Guarda no cache do Actions a mídia pesada (fora do git) das datas de ontem em diante.

    python nuvem/media.py pack     # copia para ./media/ mantendo os caminhos (o workflow salva no cache)
"""
import datetime as dt, re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXT = {".mp4", ".mp3", ".wav", ".m4a", ".jpg", ".png"}
SKIP = ("media/", "branding/", ".git/", "data/backup", "tiktok-manual/", "nuvem/", "criador-de-videos/assets/")


_DONE: dict = {}


def _done(day: str) -> bool:
    """Data já agendada inteira no YouTube: a mídia não é mais necessária na nuvem."""
    if day not in _DONE:
        sys.path.insert(0, str(ROOT))
        import buffer
        _DONE[day] = bool(buffer.day_status(day)["complete"])
    return _DONE[day]


def pack():
    keep_from = (dt.datetime.utcnow().date() - dt.timedelta(days=1)).isoformat()
    out = ROOT / "media"
    shutil.rmtree(out, ignore_errors=True)
    n = 0
    for p in ROOT.rglob("*"):
        rel = p.relative_to(ROOT).as_posix()
        if p.suffix.lower() not in EXT or not p.is_file() or rel.startswith(SKIP) or "/data/" not in "/" + rel:
            continue
        m = re.search(r"\d{4}-\d{2}-\d{2}", rel)
        if m and (m.group(0) < keep_from or _done(m.group(0))):
            continue
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)
        n += 1
    print(f"media: {n} arquivos guardados")


if __name__ == "__main__":
    {"pack": pack}[sys.argv[1]]()
