"""Reservas de revisão para dois Agentes de Qualidade em paralelo (QA 1 = pipeline diário, QA 2 = dupla do Criador 2).

Cada vídeo (data + slot) só é revisado por quem o reservou: `data/claims/<data>/slot-N.json`, criado com
O_CREAT|O_EXCL e conferido por releitura (disco de rede). Cada comando do qa.py renova a reserva; reserva sem
renovação há STALE_MIN minutos é abandonada (container reciclado) e pode ser tomada pelo outro.
`qa.py verdict` libera a reserva. `locked()` protege o ler-mesclar-gravar de data/qa/<data>.json.

Quem sou eu: variável QA_WORKER ou `qa.py --reviewer qa-2 ...`; padrão "qa-1".
"""
from __future__ import annotations
import contextlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import config as C

CLAIMS = C.DATA / "claims"
STALE_MIN = 30          # a revisão visual (olhar as folhas) pode levar alguns minutos por vídeo
DEFAULT = "qa-1"


def me() -> str:
    return os.environ.get("QA_WORKER") or DEFAULT


def _read(p: Path):
    try:
        return json.loads(p.read_text())
    except Exception:
        return None


def path(day: str, slot: int) -> Path:
    return CLAIMS / day / f"slot-{slot}.json"


def holder(day: str, slot: int) -> dict | None:
    p = path(day, slot)
    try:
        if time.time() - p.stat().st_mtime > STALE_MIN * 60:
            return None
    except FileNotFoundError:
        return None
    return _read(p) or {"worker": "?"}


def held_by_other(day: str, slot: int) -> str | None:
    h = holder(day, slot)
    return h.get("worker") if h and h.get("worker") != me() else None


def acquire(day: str, slot: int) -> bool:
    """True = a revisão deste vídeo é sua (inclui já ser sua: renova)."""
    if os.environ.get("QA_NO_CLAIMS"):
        return True
    p = path(day, slot)
    p.parent.mkdir(parents=True, exist_ok=True)
    cur = holder(day, slot)
    if cur and cur.get("worker") == me():
        p.touch()
        return True
    if cur:
        return False
    with contextlib.suppress(FileNotFoundError):
        p.unlink()                      # abandonada
    token = f"{me()}|{os.getpid()}|{time.time()}"
    try:
        fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w") as f:
        json.dump({"worker": me(), "token": token, "date": day, "slot": slot,
                   "since": datetime.now(timezone.utc).isoformat(timespec="seconds")}, f)
    time.sleep(1.5)
    return (_read(p) or {}).get("token") == token


def release(day: str, slot: int, force: bool = False) -> None:
    p = path(day, slot)
    cur = _read(p)
    if cur is None or force or cur.get("worker") == me():
        with contextlib.suppress(FileNotFoundError):
            p.unlink()


@contextlib.contextmanager
def locked(name: str, timeout: float = 120.0):
    """Trava curta para ler-mesclar-gravar um arquivo compartilhado. Trava com > 5 min é velha."""
    p = CLAIMS / "_locks" / f"{name}.lock"
    p.parent.mkdir(parents=True, exist_ok=True)
    t0, got = time.time(), False
    while time.time() - t0 < timeout:
        try:
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            os.write(fd, me().encode())
            os.close(fd)
            got = True
            break
        except FileExistsError:
            with contextlib.suppress(FileNotFoundError):
                if time.time() - p.stat().st_mtime > 300:
                    p.unlink()
                    continue
            time.sleep(0.5)
    if not got:
        print(f"[qa_claims] trava {name} ocupada há {timeout:.0f}s; seguindo sem ela", file=sys.stderr)
    try:
        yield
    finally:
        if got:
            with contextlib.suppress(FileNotFoundError):
                p.unlink()
