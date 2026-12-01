"""Aprende os melhores horários por plataforma (Thompson sampling com horas vizinhas suavizadas).

Cada post vira um teste: o horário (hora local dos EUA) em que saiu e quantas visualizações teve perto de 24 h,
comparado com a mediana dos posts anteriores do canal (assim um tema forte ou o canal crescendo não confundem o
horário). Horários pouco testados têm mais incerteza e por isso ainda são sorteados de vez em quando; os que vão
bem passam a ser escolhidos quase sempre.
"""
from __future__ import annotations
import math
import random
import statistics
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import config as C


def views_at_24h(post: dict) -> float | None:
    """Visualizações normalizadas para 24 h a partir das medições guardadas."""
    lo, hi = C.REWARD_WINDOW_H
    snaps = [s for s in post.get("snapshots", []) if lo <= s["age_h"] <= hi and s.get("views") is not None]
    if not snaps:
        return None
    best = min(snaps, key=lambda s: abs(s["age_h"] - C.REWARD_AGE_H))
    # crescimento de Shorts nas primeiras 48 h é mais ou menos linear no log; ajuste simples e conservador
    return best["views"] * (C.REWARD_AGE_H / best["age_h"]) ** 0.7


def compute_rewards(posts: list[dict], platform: str) -> list[dict]:
    """Preenche post['reward'] (log views 24h - mediana dos BASELINE_N anteriores). Retorna os medidos."""
    mine = [p for p in posts if p["platform"] == platform and p.get("state") == "published"]
    mine.sort(key=lambda p: p["publish_at_utc"])
    history: list[float] = []
    measured = []
    for p in mine:
        v = views_at_24h(p)
        if v is None:
            continue
        lv = math.log1p(v)
        if len(history) >= 3:
            p["reward"] = round(lv - statistics.median(history[-C.BASELINE_N:]), 4)
            measured.append(p)
        else:
            p["reward"] = None          # primeiros posts só formam a linha de base
        p["views_24h"] = round(v, 1)
        history.append(lv)
    return measured


def _is_weekend(p: dict) -> bool:
    return p.get("weekday", 0) >= 5


def posterior(posts: list[dict], platform: str, weekend: bool | None = None) -> dict[int, tuple[float, float, float]]:
    """{hora: (média, desvio, n efetivo)} da recompensa esperada em cada hora."""
    measured = [p for p in compute_rewards(posts, platform) if p.get("reward") is not None]
    if weekend is not None:
        same = [p for p in measured if _is_weekend(p) == weekend]
        if len(same) >= C.SPLIT_WEEKEND_AFTER:
            measured = same
    rewards = [p["reward"] for p in measured]
    noise = C.NOISE_SD
    if len(rewards) >= 20:
        noise = max(0.3, statistics.pstdev(rewards))
    prior_var = C.PRIOR_SD ** 2
    bonus = C.PRIOR_BONUS.get(platform, {})
    out = {}
    for h in C.CANDIDATE_HOURS:
        w_sum = 0.0
        r_sum = 0.0
        for p in measured:
            d = abs(p["local_hour"] - h)
            w = 1.0 if d == 0 else (C.NEIGHBOR_WEIGHT if d == 1 else 0.0)
            w_sum += w
            r_sum += w * p["reward"]
        m0 = bonus.get(h, 0.0)
        prec = 1 / prior_var + w_sum / noise ** 2
        mean = (m0 / prior_var + r_sum / noise ** 2) / prec
        out[h] = (mean, math.sqrt(1 / prec), w_sum)
    return out


def choose_times(posts: list[dict], platform: str, day_local: datetime.date, n: int,
                 now_utc: datetime, rng: random.Random | None = None,
                 taken: list[datetime] | None = None) -> list[dict]:
    """Escolhe n horários para o dia (horário local dos EUA). Retorna [{hour, publish_at_utc, sample, mean, sd}]."""
    rng = rng or random.Random()
    tz = ZoneInfo(C.AUDIENCE_TZ)
    weekend = day_local.weekday() >= 5
    post = posterior(posts, platform, weekend)
    samples = []
    minute = rng.randrange(0, 56, 5)       # mesmo minuto no dia todo: horas vizinhas ficam a 60 min certinhos
    for h, (m, sd, n_eff) in post.items():
        when = datetime(day_local.year, day_local.month, day_local.day, h, minute, tzinfo=tz)
        if when.astimezone(ZoneInfo("UTC")) < now_utc + timedelta(minutes=C.LEAD_MIN):
            continue
        samples.append((rng.gauss(m, sd), h, when, m, sd, n_eff))
    samples.sort(reverse=True)
    chosen: list[dict] = []
    used = list(taken or [])
    for s, h, when, m, sd, n_eff in samples:
        if len(chosen) >= n:
            break
        if any(abs((when - t).total_seconds()) < C.MIN_GAP_MIN * 60 for t in used):
            continue
        used.append(when)
        chosen.append({"hour": h, "local": when.isoformat(), "publish_at_utc": when.astimezone(ZoneInfo("UTC")),
                       "sample": round(s, 3), "mean": round(m, 3), "sd": round(sd, 3), "n_eff": round(n_eff, 1)})
    chosen.sort(key=lambda c: c["publish_at_utc"])
    return chosen


def summary(posts: list[dict], platform: str) -> list[str]:
    post = posterior(posts, platform)
    ranked = sorted(post.items(), key=lambda kv: kv[1][0], reverse=True)
    lines = []
    for h, (m, sd, n) in ranked:
        lines.append(f"{h:02d}h  esperado {m:+.2f}  ±{sd:.2f}  testes {n:.1f}")
    return lines
