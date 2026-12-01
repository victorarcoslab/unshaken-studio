"""Reservas (claims) para dois ou mais Criadores de Vídeos renderizarem em paralelo, cada um num container da nuvem.

Cada slot de um dia só é renderizado por quem o reservou. A reserva é um arquivo
`data/claims/<data>/slot-N.json` criado com O_CREAT|O_EXCL (só um consegue criar) e conferido por releitura.
Enquanto renderiza, o dono "bate o ponto" (heartbeat) a cada minuto; reserva sem ponto há STALE_MIN minutos
é considerada abandonada (container reciclado) e pode ser tomada por outro.

  python claims.py status [--date D]         quem está com o quê
  python claims.py next --worker criador-2   próxima (data, slot) livre para renderizar: imprime "D N" ou nada
                                             (só olha; quem reserva de verdade é o video_creator.py ao renderizar)
  python claims.py release --date D --slot N tira uma reserva (só se travou)

Também há `locked(nome)`: trava curta para ler-mesclar-gravar arquivos compartilhados (manifest, variant_history).
Nunca falha a ponto de parar um render: em dúvida, segue sem trava e avisa.
"""
from __future__ import annotations
import argparse
import contextlib
import json
import os
import socket
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
CLAIMS = BASE / "data" / "claims"
VIDEOS = BASE / "data" / "videos"
NARR = BASE.parent / "narrador" / "data" / "audio"
STALE_MIN = 20          # sem heartbeat há 20 min = reserva abandonada
ACTIVE_MIN = 10         # arquivo slot-N.* mexido há < 10 min = alguém (talvez sem reserva) está renderizando
HEARTBEAT_SEC = 60


def worker_id() -> str:
    return os.environ.get("VIDEO_WORKER") or f"criador@{socket.gethostname()}"


def _now() -> float:
    return time.time()


def _read(p: Path):
    try:
        return json.loads(p.read_text())
    except Exception:
        return None


def claim_path(date: str, slot: int) -> Path:
    return CLAIMS / date / f"slot-{slot}.json"


def holder(date: str, slot: int) -> dict | None:
    """Reserva viva do slot (ou None se livre/abandonada)."""
    p = claim_path(date, slot)
    if not p.exists():
        return None
    try:
        mt = p.stat().st_mtime
    except FileNotFoundError:
        return None
    d = _read(p) or {"worker": "?"}
    # no disco de rede o touch() nem sempre "pega": vale o maior entre mtime e o campo "beat" gravado no arquivo
    last = max(mt, float(d.get("beat") or 0))
    if _now() - last > STALE_MIN * 60:
        return None
    return d


def recently_active(date: str, slot: int) -> bool:
    """Alguém mexeu em slot-N.* (exceto o plano) nos últimos ACTIVE_MIN minutos: render em andamento sem reserva."""
    d = VIDEOS / date
    if not d.exists():
        return False
    for f in d.glob(f"slot-{slot}.*"):
        if f.name.endswith(".plan.json"):
            continue
        try:
            age = _now() - f.stat().st_mtime
        except FileNotFoundError:
            continue
        if age < ACTIVE_MIN * 60 or (f.name.endswith(".mix.wav") and age < STALE_MIN * 60):
            return True
    return False


def acquire(date: str, slot: int, worker: str | None = None) -> bool:
    """Tenta reservar. True = é seu (inclui o caso de já ser seu)."""
    worker = worker or worker_id()
    p = claim_path(date, slot)
    p.parent.mkdir(parents=True, exist_ok=True)
    cur = holder(date, slot)
    if cur and cur.get("worker") == worker:
        beat(p)
        return True
    if cur:
        return False
    if p.exists():                       # abandonada: apaga e disputa de novo
        with contextlib.suppress(FileNotFoundError):
            p.unlink()
    token = f"{worker}|{os.getpid()}|{_now()}"
    rec = {"worker": worker, "token": token, "date": date, "slot": slot, "beat": _now(),
           "since": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    try:
        fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w") as f:
        json.dump(rec, f)
    time.sleep(1.5)                      # disco de rede: confere se o arquivo que ficou é o nosso
    got = _read(p) or {}
    return got.get("token") == token


def beat(p: Path) -> None:
    """Heartbeat que sobrevive ao disco de rede: regrava o arquivo com "beat" = agora (não só touch)."""
    d = _read(p)
    if d:
        d["beat"] = _now()
        write_atomic(p, json.dumps(d))


def release(date: str, slot: int, worker: str | None = None, force: bool = False) -> None:
    p = claim_path(date, slot)
    cur = _read(p)
    if cur is None:
        with contextlib.suppress(FileNotFoundError):
            p.unlink()
        return
    if force or cur.get("worker") == (worker or worker_id()):
        with contextlib.suppress(FileNotFoundError):
            p.unlink()


class Heartbeat:
    """Toca o arquivo da reserva a cada minuto enquanto o render roda."""
    def __init__(self, date: str, slot: int):
        self.p = claim_path(date, slot)
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self._stop.wait(HEARTBEAT_SEC):
            with contextlib.suppress(Exception):
                beat(self.p)

    def __enter__(self):
        self._t.start()
        return self

    def __exit__(self, *a):
        self._stop.set()


@contextlib.contextmanager
def locked(name: str, timeout: float = 120.0):
    """Trava curta (segundos) para ler-mesclar-gravar um arquivo compartilhado. Trava com > 5 min é velha."""
    p = CLAIMS / "_locks" / f"{name}.lock"
    p.parent.mkdir(parents=True, exist_ok=True)
    t0 = _now()
    got = False
    while _now() - t0 < timeout:
        try:
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            os.write(fd, worker_id().encode())
            os.close(fd)
            got = True
            break
        except FileExistsError:
            with contextlib.suppress(FileNotFoundError):
                if _now() - p.stat().st_mtime > 300:
                    p.unlink()
                    continue
            time.sleep(0.5)
    if not got:
        print(f"[claims] trava {name} ocupada há {timeout:.0f}s; seguindo sem ela", file=sys.stderr)
    try:
        yield
    finally:
        if got:
            with contextlib.suppress(FileNotFoundError):
                p.unlink()


def write_atomic(p: Path, text: str) -> None:
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    tmp.write_text(text)
    os.replace(tmp, p)


# ---------- o que falta renderizar ----------
def _ready_slots(date: str) -> set[int]:
    m = _read(VIDEOS / date / "manifest.json") or {}
    return {it["slot"] for it in m.get("items", []) if it.get("status") in ("ready", "needs_review")
            and (VIDEOS / date / f"slot-{it['slot']}.mp4").exists()}


def _plan_filled(date: str, slot: int) -> bool:
    p = _read(VIDEOS / date / f"slot-{slot}.plan.json")
    if not p:
        return False
    shots = p.get("shots", p) if isinstance(p, dict) else p
    return bool(shots) and all((s.get("scene") or s.get("spec")) for s in shots if isinstance(s, dict))


def pending(dates: list[str]) -> list[tuple[str, int, str]]:
    """(data, slot, situação) dos slots que têm narração e ainda não têm vídeo. situação: free | plan_empty | busy:<quem>."""
    out = []
    for d in dates:
        nm = _read(NARR / d / "manifest.json")
        if not nm:
            continue
        done = _ready_slots(d)
        for it in nm.get("items", []):
            s = it.get("slot")
            if s is None or s in done or it.get("status") not in ("ready", "needs_review"):
                continue
            h = holder(d, s)
            if h:
                out.append((d, s, f"busy:{h.get('worker')}"))
            elif recently_active(d, s):
                out.append((d, s, "busy:sem-reserva"))
            elif not _plan_filled(d, s):
                out.append((d, s, "plan_empty"))
            else:
                out.append((d, s, "free"))
    return out


def window_dates() -> list[str]:
    """Ordem de prioridade: hoje+1 .. hoje+7 (o buffer, AHEAD de buffer.py) e por último hoje (extras/refações)."""
    t = datetime.now(timezone.utc).date()
    return [(t + timedelta(days=i)).isoformat() for i in (*range(1, 8), 0)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["status", "next", "release"])
    ap.add_argument("--date")
    ap.add_argument("--slot", type=int)
    ap.add_argument("--worker")
    ap.add_argument("--include-empty-plans", action="store_true",
                    help="next também devolve slots com plano vazio (você escreve as cenas antes de renderizar)")
    a = ap.parse_args()
    if a.worker:
        os.environ["VIDEO_WORKER"] = a.worker
    dates = [a.date] if a.date else window_dates()
    if a.cmd == "release":
        release(a.date, a.slot, force=True)
        print(f"reserva {a.date} slot {a.slot} liberada")
        return
    rows = pending(dates)
    if a.cmd == "next":
        for d, s, st in rows:
            if st == "free" or (a.include_empty_plans and st == "plan_empty"):
                print(f"{d} {s}" + ("" if st == "free" else " plan_empty"))
                return
        return
    if not rows:
        print("nada pendente nas datas", ", ".join(dates))
    for d, s, st in rows:
        print(f"{d} slot {s}: {st}")


if __name__ == "__main__":
    main()
