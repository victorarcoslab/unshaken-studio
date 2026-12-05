"""Movimento real dentro de cada tomada (2026-12-05, pedido do Victor: "faça o que for necessário para monetizar").

Por quê: a regra de conteúdo inautêntico do YouTube cita "slideshow de imagens" como exemplo de canal que não
monetiza. Uma ilustração parada com zoom lento por 3-4 s é lida assim. Este módulo troca a imagem única de cada
tomada por uma SEQUÊNCIA curta de desenhos, feita pelo mesmo motor (mesmo traço, mesmos personagens):

- bonecos (pacote traco): o personagem entra na pose com um movimento de ~0,4 s e o corpo continua vivo (braços e cabeça balançam de leve) até o fim da tomada;
- documentais (pacote quadro): barras e linhas crescem, o número conta até o valor, itens de lista, eventos,
  pinos do mapa e forças da planta entram um a um, com fusão curta entre os passos.

Uso (o mesmo nos Shorts e no vídeo longo):
    seq = sequencia(desenhar, beat, dur, base)     # -> [(arquivo.jpg, segundos), ...] ou None (= usar a imagem única)
`desenhar(beat, caminho)` grava um JPG do beat. Qualquer erro devolve None: o vídeo sai como antes, nunca quebra.
Custo: ~9 desenhos por tomada de bonecos; MOVIMENTO_MAX_S (padrão 420 s) é o teto por vídeo.
Liga/desliga: MOVIMENTO=0 no ambiente, ou "movimento": false em nuvem/modo.json ou longo/modo.json.
"""
from __future__ import annotations
import copy, json, math, os, re
from pathlib import Path

FPS_ANIM = float(os.environ.get("MOVIMENTO_FPS", "6"))      # desenhos por segundo (animação "em quatro")
MAX_S = float(os.environ.get("MOVIMENTO_MAX_S", "420"))     # teto de tempo de desenho por vídeo; depois dele as tomadas saem paradas
_gasto = [0.0]


def novo_video():
    """Zera o teto de tempo (chamar uma vez por vídeo)."""
    _gasto[0] = 0.0
ENTRADA = 0.42                                              # s do movimento de entrada na pose
PERIODO = 1.67                                              # s de um ciclo do balanço
_AQUI = Path(__file__).resolve().parent


def ligado() -> bool:
    if os.environ.get("MOVIMENTO", "1") == "0":
        return False
    for p in (_AQUI.parent / "nuvem" / "modo.json", _AQUI.parent / "longo" / "modo.json", _AQUI / "modo.json"):
        try:
            if json.loads(p.read_text()).get("movimento") is False:
                return False
        except Exception:  # noqa: BLE001
            pass
    return True


def _ease(p: float) -> float:
    p = max(0.0, min(1.0, p))
    return 1 - (1 - p) ** 3


# ------------------------------------------------------------------ bonecos (traco)
def _mix_pose(a: dict, b: dict, p: float) -> dict:
    """Pose entre a e b (ângulos em graus). Marcas não numéricas (mãos, sentado) vêm de b."""
    out = dict(b)
    for k in ("b", "f", "lb", "lf"):
        out[k] = tuple(a[k][i] + (b[k][i] - a[k][i]) * p for i in range(2))
    for k in ("lean", "tilt", "lift", "shoulder"):
        va, vb = a.get(k, 0), b.get(k, 0)
        if va or vb:
            out[k] = va + (vb - va) * p
    return out


def _balanco(pose: dict, s: float, forca: float) -> dict:
    """A mesma pose com braços e cabeça um pouco deslocados; s = seno da fase (-1..1). Um seno só: a ida e a volta
    do balanço usam os mesmos desenhos (metade do custo). Pernas não mexem (o pé não escorrega)."""
    out = dict(pose)
    r = lambda v: round(v, 2)
    if not pose.get("hide_hands"):
        f, b = pose["f"], pose["b"]
        out["f"] = (r(f[0] + 5.5 * forca * s), r(f[1] + 8.5 * forca * s))
        out["b"] = (r(b[0] - 3.0 * forca * s), r(b[1] - 4.0 * forca * s))
    out["tilt"] = r(pose.get("tilt", 0) + 2.8 * forca * s)
    if not pose.get("sit"):
        out["lean"] = r(pose.get("lean", 0) + 0.9 * forca * s)
    return out


def _plano_bonecos(beat: dict, dur: float):
    """Cada passo = o mesmo beat + "_poses": {nome da pose: ângulos daquele instante}. A pose é trocada pelo nome
    original (o desenhista tem regras por nome: laptop na pose "type", ponta do pé na "walk"...), só durante o desenho."""
    import traco
    from traco import boneco
    P = boneco.POSES
    b = traco.normalize(copy.deepcopy(beat))
    nomes = []
    for a in b.get("actors") or []:
        if a["pose"] not in nomes:
            nomes.append(a["pose"])
    if not nomes:
        return None
    alvo = {n: dict(P[n]) for n in nomes}
    # de onde cada um vem: em pé relaxado (ou sentado, se a pose final é sentada: ninguém "levanta" no meio da frase)
    origem = {n: dict(P["sit"] if alvo[n].get("sit") else P["stand"]) for n in nomes}

    def quadro(poses: dict, completo: bool) -> dict:
        q = copy.deepcopy(b)
        q["_poses"] = poses
        if not completo:
            q["label"], q["fx"] = None, []
        return q

    passo = 1.0 / FPS_ANIM
    plano = []
    t_in = min(ENTRADA, dur * 0.3)
    n_in = max(2, round(t_in / passo))
    for j in range(n_in):                       # entrada: da pose relaxada até a pose da tomada
        p = _ease((j + 0.35) / n_in)
        plano.append((quadro({n: _mix_pose(origem[n], alvo[n], p) for n in nomes}, True), t_in / n_in))
    resto = dur - t_in
    n_ciclo = max(2, round(PERIODO / passo))    # o balanço repete: só n_ciclo desenhos, quantos segundos a tomada tiver
    ciclo = []
    for j in range(n_ciclo):
        sn = round(math.cos(2 * math.pi * j / n_ciclo), 3)      # cos: começa no extremo e volta pelos mesmos desenhos
        ciclo.append(quadro({n: _balanco(alvo[n], sn if i % 2 == 0 else -sn, 1.0 if i == 0 else 0.6)
                             for i, n in enumerate(nomes)}, True))
    n = max(1, int(math.ceil(resto / passo)))
    for j in range(n):
        plano.append((ciclo[j % n_ciclo], min(passo, resto - j * passo) if j == n - 1 else passo))
    return plano


def _desenhar_com_poses(desenhar, q: dict, f: str):
    poses = q.get("_poses")
    if not poses:
        return desenhar(q, f)
    from traco import boneco
    antes = {n: boneco.POSES[n] for n in poses}
    try:
        boneco.POSES.update(poses)
        return desenhar({k: v for k, v in q.items() if k != "_poses"}, f)
    finally:
        boneco.POSES.update(antes)


# ------------------------------------------------------------------ documentais (quadro)
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _contar(valor, p: float):
    """'$5.9B' com p=0.5 -> '$3.0B'. Ano (1962) e texto sem número ficam como estão."""
    s = str(valor)
    m = _NUM.search(s)
    if not m:
        return valor
    bruto = m.group(0)
    try:
        v = float(bruto.replace(",", ""))
    except ValueError:
        return valor
    if "." not in bruto and "," not in bruto and 1000 <= v <= 2100 and len(s.strip()) <= 5:
        return valor
    casas = len(bruto.split(".")[1]) if "." in bruto else 0
    x = v * p
    txt = f"{x:,.{casas}f}" if "," in bruto else f"{x:.{casas}f}"
    return s[:m.start()] + txt + s[m.end():]


def _pontos(b: dict):
    out = []
    for p in b.get("points") or b.get("data") or []:
        if isinstance(p, dict):
            lab, val = p.get("label") or p.get("x"), p.get("value") if "value" in p else p.get("y")
        elif isinstance(p, (list, tuple)) and len(p) >= 2:
            lab, val = p[0], p[1]
        else:
            continue
        try:
            out.append([lab, float(str(val).replace(",", "").replace("$", "").replace("%", ""))])
        except (TypeError, ValueError):
            return None
    return out


def _passos_doc(beat: dict):
    """Lista de (beat, peso) do menos ao mais completo; o último é o beat inteiro. None = este tipo não anima."""
    b = beat
    kind = str(b.get("kind") or "title").lower()

    def com(**kw):
        q = copy.deepcopy(b)
        q.update(kw)
        return q
    if kind == "stat":
        ps = [0.12, 0.3, 0.5, 0.68, 0.82, 0.92]
        if _contar(b.get("value", ""), 0.5) == b.get("value"):
            return None
        return [(com(value=_contar(b.get("value"), p), trend="none"), 1) for p in ps] + [(b, 0)]
    if kind == "chart":
        pts = _pontos(b)
        if not pts or len(pts) < 2:
            return None
        vmax, vmin = max(v for _, v in pts), min(0.0, min(v for _, v in pts))
        n, out = len(pts), []
        for s in range(1, 9):
            p = s / 9.0
            cur = [[lab, v * _ease(p * (n + 2) / 3 - i / 3.0)] for i, (lab, v) in enumerate(pts)]
            out.append((com(points=cur, vmax=vmax, vmin=vmin), 1))
        return out + [(b, 0)]
    for campo, tipos in (("items", ("list",)), ("objects", ("object",)), ("bodies", ("space",))):
        if kind in tipos:
            xs = b.get(campo)
            if not isinstance(xs, list) or len(xs) < 2:
                return None
            out = []
            for k in range(1, len(xs)):
                out.append((com(**{campo: xs[:k]}), 3))
            return out + [(b, 0)]
    if kind == "timeline":                    # os eventos ficam no lugar; o destaque anda até o evento narrado
        ev, fim = b.get("events"), b.get("focus")
        if not isinstance(ev, list) or not isinstance(fim, int) or not (1 <= fim < len(ev)):
            return None
        return [(com(focus=k), 3) for k in range(fim)] + [(b, 0)]
    if kind == "compare":
        if not (isinstance(b.get("left"), dict) and isinstance(b.get("right"), dict)):
            return None
        vazio = {"name": "", "value": ""}
        return [(com(right=vazio, winner="none"), 3), (com(winner="none"), 3), (b, 0)]
    if kind == "map":
        pins, arrows = b.get("pins") or [], b.get("arrows") or []
        if not (b.get("focus") or b.get("highlight")) or not (pins or arrows):
            return None                       # sem região fixa o mapa mudaria de enquadramento a cada pino
        base = com(focus=b.get("focus") or b.get("highlight"))
        out = [({**base, "pins": pins[:k], "arrows": []}, 3) for k in range(0, len(pins) + (1 if arrows else 0))]
        out += [({**base, "arrows": arrows[:k]}, 3) for k in range(1, len(arrows))]
        return out + [(base, 0)]
    if kind == "blueprint":
        forces, calls = b.get("forces") or [], b.get("callouts") or []
        if not (forces or calls or b.get("crack")):
            return None
        out = [(com(forces=[], callouts=[], crack=False), 3)]
        out += [(com(forces=forces[:k], callouts=[], crack=False), 3) for k in range(1, len(forces) + 1)]
        if b.get("crack"):
            out.append((com(callouts=[]), 3))
        out += [(com(callouts=calls[:k]), 3) for k in range(1, len(calls))]
        return out + [(b, 0)]
    return None


def _plano_doc(beat: dict, dur: float):
    passos = _passos_doc(beat)
    if not passos:
        return None
    kind = str(beat.get("kind")).lower()
    conta = kind in ("stat", "chart")                 # animação contínua: desenhos rápidos, sem fusão
    janela = min(1.3, dur * 0.5) if conta else min(dur * 0.7, 0.9 * (len(passos) - 1) + 0.6)
    n = len(passos) - 1
    cada = janela / max(1, n)
    plano = [(q, cada) for q, _ in passos[:-1]]
    plano.append((passos[-1][0], max(0.05, dur - janela)))
    return plano, (0 if conta else 2)


# ------------------------------------------------------------------ sequência
def sequencia(desenhar, beat: dict, dur: float, base, log=None):
    """[(jpg, segundos)] da tomada, ou None para usar a imagem única de sempre. `base` = caminho sem extensão."""
    if not ligado() or not isinstance(beat, dict) or dur < 1.2 or _gasto[0] > MAX_S:
        return None
    import time
    t0 = time.time()
    try:
        doc = "kind" in beat and not beat.get("actors")
        if doc:
            r = _plano_doc(beat, dur)
            if not r:
                return None
            plano, fundir = r
        else:
            r = _plano_bonecos(beat, dur)
            if not r:
                return None
            plano, fundir = r, 0
        feitos: dict[str, str] = {}
        seq = []
        for q, seg in plano:
            chave = json.dumps(q, sort_keys=True, default=str)
            if chave not in feitos:
                f = f"{base}-m{len(feitos):02d}.jpg"
                _desenhar_com_poses(desenhar, q, f)
                feitos[chave] = f
            if seq and seq[-1][0] == feitos[chave]:
                seq[-1] = (seq[-1][0], seq[-1][1] + seg)
            else:
                seq.append((feitos[chave], seg))
        if fundir and len(seq) > 1:
            seq = _fundir(seq, fundir, base)
        _gasto[0] += time.time() - t0
        return seq if len(seq) > 1 else None
    except Exception as e:  # noqa: BLE001 - movimento é enfeite: se falhar, a tomada sai com a imagem única
        if log:
            log(f"[movimento] tomada sem movimento ({type(e).__name__}: {str(e)[:90]})")
        return None


def _fundir(seq, n: int, base):
    """Entre dois passos, n imagens misturadas (fusão curta tirada do passo seguinte)."""
    from PIL import Image
    out = [seq[0]]
    t = 1.0 / 12
    for i in range(1, len(seq)):
        seg = seq[i][1]
        a, b = Image.open(out[-1][0]).convert("RGB"), Image.open(seq[i][0]).convert("RGB")
        if a.size != b.size or seg < t * n * 2:
            out.append(seq[i])
            continue
        for j in range(1, n + 1):
            f = f"{base}-f{i:02d}{j}.jpg"
            Image.blend(a, b, j / (n + 1)).save(f, quality=92)
            out.append((f, t))
        out.append((seq[i][0], seg - t * n))
    return out


def no_instante(seq, t: float):
    """Arquivo da sequência que está na tela no instante t (s desde o começo da tomada)."""
    acc = 0.0
    for f, seg in seq:
        acc += seg
        if t < acc:
            return f
    return seq[-1][0]
