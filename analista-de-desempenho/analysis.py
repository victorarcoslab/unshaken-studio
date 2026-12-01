"""Análise: para cada resultado (views, retenção, gancho, engajamento...) mede o efeito de cada escolha
(tipo de gancho, estrutura, CTA, tema, título, hashtags, duração...) TODAS AO MESMO TEMPO (regressão ridge),
para que um tema bom não faça um gancho fraco parecer bom. Bootstrap dá a chance de o efeito ser real."""
from __future__ import annotations
import math
import statistics
from collections import Counter, defaultdict

import numpy as np

import settings as S

# Qual agente "dono" de cada dimensão
OWNER = {
    "hook_type": "scriptwriter", "structure": "scriptwriter", "cta_type": "scriptwriter", "length": "scriptwriter",
    "hook_words": "scriptwriter", "hook_has_number": "scriptwriter", "hook_says_you": "scriptwriter",
    "retention_devices": "scriptwriter", "n_characters": "scriptwriter", "has_disclaimer": "scriptwriter",
    "topic_category": "trend_hunter", "format": "trend_hunter", "trend_score": "trend_hunter",
    "trend_confidence": "trend_hunter", "trend_source": "trend_hunter",
    "title_len": "seo_king", "title_has_number": "seo_king", "title_has_money": "seo_king",
    "title_question": "seo_king", "title_you": "seo_king", "title_two_part": "seo_king", "title_starts": "seo_king",
    "primary_keyword": "seo_king", "n_tags": "seo_king", "cover_words": "seo_king", "hashtag": "seo_king",
    "image_provider": "video_creator", "shots_per_10s": "video_creator", "music": "video_creator",
    "hour_block": "publisher", "weekend": "publisher", "platform": "publisher",
}


def design(rows: list[dict], min_count: int = 2):
    """Matriz one-hot. Valores com menos de min_count vídeos ficam de fora da regressão (mas aparecem em 'explore')."""
    cols: list[tuple[str, str]] = []
    counts: Counter = Counter()
    for r in rows:
        for k, v in r["features"].items():
            if k == "hashtags":
                for h in v or []:
                    counts[("hashtag", h)] += 1
            elif v is not None:
                counts[(k, str(v))] += 1
        counts[("platform", r["platform"])] += 1
    n = len(rows)
    for (k, v), c in sorted(counts.items()):
        if c >= min_count and c <= n - 1 or (k == "platform" and 0 < c < n):
            cols.append((k, v))
    idx = {c: i for i, c in enumerate(cols)}
    X = np.zeros((n, len(cols)))
    for i, r in enumerate(rows):
        for k, v in r["features"].items():
            if k == "hashtags":
                for h in v or []:
                    if ("hashtag", h) in idx:
                        X[i, idx[("hashtag", h)]] = 1
            elif v is not None and (k, str(v)) in idx:
                X[i, idx[(k, str(v))]] = 1
        if ("platform", r["platform"]) in idx:
            X[i, idx[("platform", r["platform"])]] = 1
    return X, cols, counts


def _unused_ridge(X, y, lam):
    mu = y.mean()
    xm = X.mean(0)
    Xc = X - xm
    A = Xc.T @ Xc + lam * np.eye(X.shape[1])
    b = np.linalg.solve(A, Xc.T @ (y - mu))
    return b


def effects(rows: list[dict], outcome: str, seed: int = 7) -> list[dict]:
    """Ridge bayesiana: cada efeito tem um prior N(0, tau) e o ruído vem dos dados. A chance de o efeito ser
    positivo sai da posterior (normal). Conservador de propósito: o ruído nunca é tomado como menor que 70% do
    desvio total, então com poucos vídeos quase tudo fica em 'testing'."""
    rs = [r for r in rows if r["outcomes"].get(outcome) is not None and not r.get("excluded")]
    if len(rs) < 4:
        return []
    X, cols, counts = design(rs)
    if not cols:
        return []
    y = np.array([float(r["outcomes"][outcome]) for r in rs])
    n, p = X.shape
    sd = float(y.std()) or 1.0
    tau = S.PRIOR_EFFECT_SD * sd
    Xc = X - X.mean(0)
    yc = y - y.mean()
    sigma2 = sd ** 2
    for _ in range(3):        # estima o ruído e refaz
        lam = sigma2 / tau ** 2
        A_ = Xc.T @ Xc + lam * np.eye(p)
        b = np.linalg.solve(A_, Xc.T @ yc)
        hat_df = float(np.trace(Xc @ np.linalg.solve(A_, Xc.T)))
        resid = yc - Xc @ b
        s2 = float(resid @ resid) / max(1.0, n - 1 - hat_df)
        sigma2 = max(s2, (S.MIN_NOISE_FRAC * sd) ** 2)
    cov = sigma2 * np.linalg.inv(A_)
    se = np.sqrt(np.clip(np.diag(cov), 1e-12, None))
    out = []
    for j, (k, v) in enumerate(cols):
        mask = X[:, j] == 1
        z = b[j] / se[j]
        out.append({"dimension": k, "value": v, "outcome": outcome, "effect": round(float(b[j]), 4),
                    "prob_positive": round(0.5 * (1 + math.erf(z / math.sqrt(2))), 3),
                    "ci80": [round(float(b[j] - 1.2816 * se[j]), 4), round(float(b[j] + 1.2816 * se[j]), 4)],
                    "n": int(mask.sum()), "n_others": int((~mask).sum()), "raw_mean": round(float(y[mask].mean()), 4),
                    "raw_mean_others": round(float(y[~mask].mean()), 4) if (~mask).any() else None,
                    "owner": OWNER.get(k, "other")})
    for e in out:
        e["verdict"] = verdict(e)
    return out


def verdict(e: dict) -> str:
    m = S.MIN_EFFECT.get(e["outcome"], 0)
    if e["n"] < S.MIN_N_VERDICT or e["n_others"] < S.MIN_N_VERDICT:
        return "testing"
    if e["effect"] >= m and e["prob_positive"] >= S.PROB_SURE:
        return "works"
    if e["effect"] <= -m and e["prob_positive"] <= 1 - S.PROB_SURE:
        return "fails"
    return "testing"


def pretty_effect(e: dict) -> str:
    o, x = e["outcome"], e["effect"]
    if o == "perf":
        return f"{(math.exp(x) - 1) * 100:+.0f}% views"
    if o == "apv":
        return f"{x:+.1f} pts avg % watched"
    if o in ("hook_hold", "engaged_rate", "search_share", "completion"):
        return f"{x * 100:+.1f} pts {o.replace('_', ' ')}"
    return f"{x:+.2f} {o.replace('_', ' ')}"


# ------------------------------------------------------------------------------------- retenção por trecho
def section_dropoff(rows: list[dict]) -> dict:
    """Quanto da audiência cada tipo de trecho (hook, setup, rehook, body, payoff, cta) perde por segundo."""
    agg = defaultdict(list)
    for r in rows:
        curve, dur, beats = r.get("curve"), r["meta"].get("duration_sec"), r["meta"].get("beats")
        if not (curve and dur and beats):
            continue
        from features import _curve_at
        for b in beats:
            if b.get("start") is None or b.get("end") is None or b["end"] - b["start"] < 0.5:
                continue
            w0 = _curve_at(curve, b["start"] / dur)
            w1 = _curve_at(curve, min(1.0, b["end"] / dur))
            agg[b["section"]].append((w0 - w1) / (b["end"] - b["start"]))
    return {k: {"loss_per_sec_pts": round(100 * statistics.mean(v), 2), "n_beats": len(v)} for k, v in agg.items()}


def drop_moments(row: dict, top: int = 3) -> list[dict]:
    """Os momentos em que mais gente saiu (janela de 2 s), com as palavras ditas ali e o trecho do roteiro."""
    curve, dur = row.get("curve"), row["meta"].get("duration_sec")
    if not (curve and dur):
        return []
    from features import _curve_at
    words, beats = row["meta"].get("words") or [], row["meta"].get("beats") or []
    loss = []
    t = 1.0
    while t + 2 <= dur:
        loss.append((t, _curve_at(curve, t / dur) - _curve_at(curve, (t + 2) / dur)))
        t += 1.0
    # o que interessa é a queda ANORMAL: perda da janela menos a perda típica das janelas vizinhas (±8 s)
    out = []
    for i, (t, l) in enumerate(loss):
        neigh = [x for j, (_, x) in enumerate(loss) if 3 <= abs(i - j) <= 8]
        if neigh:
            out.append((l - statistics.median(neigh), t))
    out.sort(reverse=True)
    picked: list[dict] = []
    for excess, t in out:
        if excess <= 0.005:
            break
        if any(abs(t - p["t"]) < 3 for p in picked):
            continue
        said = " ".join(w[2] for w in words if w[0] is not None and t - 0.5 <= w[0] <= t + 2)
        sec = next((b["section"] for b in beats if b.get("start") is not None and b["start"] <= t < b["end"]), None)
        picked.append({"t": round(t, 1), "loss_pts": round(100 * excess, 1), "section": sec, "words": said})
        if len(picked) >= top:
            break
    return picked


def explore_list(rows: list[dict], dims: list[str]) -> dict:
    """Valores que ainda têm poucos vídeos: os agentes devem testar mais antes de decidir."""
    c = Counter()
    for r in rows:
        for d in dims:
            v = r["features"].get(d)
            if v is not None:
                c[(d, str(v))] += 1
    out = defaultdict(list)
    for (d, v), n in c.items():
        if n < S.MIN_N:
            out[d].append(v)
    return dict(out)


def spearman(a: list[float], b: list[float]) -> float | None:
    if len(a) < 5:
        return None
    ra = np.argsort(np.argsort(a)); rb = np.argsort(np.argsort(b))
    return round(float(np.corrcoef(ra, rb)[0, 1]), 3)
