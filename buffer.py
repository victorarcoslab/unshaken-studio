"""Buffer de 7 dias: mostra, para hoje e os próximos 7 dias de publicação, o que já está pronto.

  python buffer.py            tabela por data (pautas, roteiros, narração, vídeos, QA, agendados no YouTube)
  python buffer.py next       imprime a próxima data de publicação incompleta (de hoje+1 a hoje+AHEAD), ou nada
  python buffer.py --json     mesmo que a tabela, em JSON
  python buffer.py drawer     a GAVETA: pautas + roteiros prontos de hoje+1 a hoje+DRAWER_DAYS
  python buffer.py drawer-next  próxima data da gaveta sem pautas ou roteiros completos, ou nada

Gaveta (pedido do the owner, 2026-11-28): Caçador e Roteirista nunca param; trabalham à frente do buffer,
deixando pautas e roteiros prontos até hoje+DRAWER_DAYS, para a produção nunca ficar sem material.

Regra do escritório (pedido do the owner, 2026-11-27; 3 -> 7 dias em 2026-11-29): os próximos 7 dias devem ter sempre os 5 vídeos
produzidos, aprovados e agendados. Todas as etapas usam a DATA DE PUBLICAÇÃO como --date.
Só lê arquivos; nunca falha.
"""
from __future__ import annotations
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

A = Path(__file__).resolve().parent
PER_DAY = 5
AHEAD = 7   # the owner 2026-11-29: uma semana à frente (era 3)
DRAWER_DAYS = 10   # gaveta: pautas + roteiros prontos até hoje+10 (3 dias além do buffer)


def _load(p: Path):
    try:
        return json.loads(p.read_text())
    except Exception:
        return None


def _count_items(data, ok=lambda it: True) -> int:
    if not data:
        return 0
    items = data if isinstance(data, list) else (data.get("items") or data.get("scripts") or data.get("topics")
                                                   or data.get("videos") or [])
    return sum(1 for it in items if isinstance(it, dict) and ok(it))


def day_status(d: str) -> dict:
    s = {"date": d}
    s["topics"] = _count_items(_load(A / "cacador-de-tendencias/data/handoff" / f"{d}.json"))
    s["scripts"] = _count_items(_load(A / "roteirista/data/scripts" / f"{d}.json"))
    s["narration"] = _count_items(_load(A / "narrador/data/audio" / d / "manifest.json"),
                                  lambda it: it.get("status") in ("ready", "needs_review"))
    s["videos"] = _count_items(_load(A / "criador-de-videos/data/videos" / d / "manifest.json"),
                               lambda it: it.get("status") in ("ready", "needs_review"))
    s["seo"] = _count_items(_load(A / "rei-do-seo/data/seo" / f"{d}.json"))
    s["qa_pass"] = _count_items(_load(A / "qualidade/data/qa" / f"{d}.json"),
                                lambda it: str(it.get("status", it.get("verdict", ""))).lower() == "pass")
    s["final_ok"] = _count_items(_load(A / "revisor-geral/data/reviews" / f"{d}.json"),
                                 lambda it: it.get("result") == "pass")   # Revisor Geral (informativo)
    posts = _load(A / "publicador/data/posts.json") or []
    s["youtube_scheduled"] = len({p.get("slot") for p in posts if isinstance(p, dict) and p.get("date") == d
                                  and p.get("platform") == "youtube" and p.get("state") in ("scheduled", "published")})
    s["complete"] = s["youtube_scheduled"] >= PER_DAY
    return s


def window() -> list[str]:
    today = datetime.now(timezone.utc).date()
    return [(today + timedelta(days=i)).isoformat() for i in range(0, AHEAD + 1)]


def drawer_status(d: str) -> dict:
    topics = _count_items(_load(A / "cacador-de-tendencias/data/handoff" / f"{d}.json"))
    scripts = _count_items(_load(A / "roteirista/data/scripts" / f"{d}.json"),
                           lambda it: it.get("status") in ("ready", "needs_review"))
    return {"date": d, "topics": topics, "scripts": scripts, "full": topics >= PER_DAY and scripts >= PER_DAY}


def drawer() -> list[dict]:
    today = datetime.now(timezone.utc).date()
    return [drawer_status((today + timedelta(days=i)).isoformat()) for i in range(1, DRAWER_DAYS + 1)]


def main():
    if "drawer-next" in sys.argv[1:]:
        for s in drawer():
            if not s["full"]:
                print(s["date"])
                return
        return
    if "drawer" in sys.argv[1:]:
        rows = drawer()
        print("date        topics  scripts  ok")
        for s in rows:
            print(f"{s['date']}  {s['topics']:>6}  {s['scripts']:>7}  " + ("yes" if s["full"] else "NO"))
        full = 0
        for s in rows:
            if not s["full"]:
                break
            full += 1
        print(f"gaveta: {full}/{DRAWER_DAYS} dias seguidos com pautas e roteiros prontos")
        return
    days = [day_status(d) for d in window()]
    if "next" in sys.argv[1:]:
        for s in days[1:]:
            if not s["complete"]:
                print(s["date"])
                return
        return
    if "--json" in sys.argv[1:]:
        print(json.dumps(days, indent=1))
        return
    cols = ["topics", "scripts", "narration", "videos", "seo", "qa_pass", "final_ok", "youtube_scheduled"]
    print("date        " + " ".join(f"{c[:9]:>9}" for c in cols) + "  ok")
    for s in days:
        print(f"{s['date']}  " + " ".join(f"{s[c]:>9}" for c in cols) + ("  yes" if s["complete"] else "  NO"))


if __name__ == "__main__":
    main()
