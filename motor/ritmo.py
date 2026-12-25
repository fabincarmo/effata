"""Do áudio para a grade de compassos: onde cai cada batida e cada divisão."""
from dataclasses import dataclass
import numpy as np


@dataclass
class Grade:
    batidas: np.ndarray     # tempo (s) de cada batida, com a primeira no começo de um compasso
    por_compasso: int       # batidas por compasso
    divisoes: int           # células por batida
    formula: tuple          # (4, 4), (6, 8)...
    fonte: str = ""
    certeza: float = 1.0

    @property
    def bordas(self):
        """Tempo de cada célula (inclui o fim da última)."""
        i = np.arange((len(self.batidas) - 1) * self.divisoes + 1) / self.divisoes
        return np.interp(i, np.arange(len(self.batidas)), self.batidas)

    @property
    def celulas_compasso(self):
        return self.por_compasso * self.divisoes

    @property
    def quartos(self):
        """Semínimas por célula."""
        return 4 * self.formula[0] / self.formula[1] / self.celulas_compasso

    @property
    def bpm(self):
        return 60 / float(np.median(np.diff(self.batidas)))


def ler_formula(texto):
    try:
        a, b = (int(v) for v in str(texto).split("/"))
        assert 1 <= a <= 15 and b in (2, 4, 8)
    except Exception:
        raise SystemExit(f"Compasso inválido: {texto}. Exemplos: 4/4, 3/4, 2/2, 6/8, 12/8.")
    composto = b == 8 and a % 3 == 0 and a >= 6
    # batidas por compasso e semicolcheias por batida
    return (a, b), (a // 3 if composto else a), (6 if composto else {2: 8, 4: 4, 8: 2}[b])


def _envelope(at, dur, larg=.03):
    """Curva de ataques das vozes. at: [(instante, peso)]."""
    t = np.arange(0, dur + .5, .01)
    e = np.zeros(len(t))
    for x, w in at:
        i0, i1 = np.searchsorted(t, [x - 4 * larg, x + 4 * larg])
        e[i0:i1] += w * np.exp(-.5 * ((t[i0:i1] - x) / larg) ** 2)
    return t, e


def explica(b, at, div):
    """Quanto dos ataques cai bem na grade: batida vale 1, metade (ou terço) menos, divisões pequenas pouco."""
    if len(b) < 3 or not at:
        return 0.0
    x, w = np.array([a[0] for a in at]), np.array([a[1] for a in at])
    pos = np.interp(x, b, np.arange(len(b)), left=np.nan, right=np.nan)
    fora = np.isnan(pos)
    m0, m1 = b[1] - b[0], b[-1] - b[-2]
    pos = np.where(fora & (x < b[0]), (x - b[0]) / m0, np.where(fora, len(b) - 1 + (x - b[-1]) / m1, np.nan_to_num(pos)))
    passo = float(np.median(np.diff(b)))
    partes = 3 if div % 3 == 0 else 2
    nota = np.zeros(len(x))
    for d, v in ((1, 1.0), (partes, .62), (2 * partes, .2)):
        dist = np.abs(pos * d - np.round(pos * d)) / d * passo
        nota = np.maximum(nota, v * np.exp(-.5 * (dist / .045) ** 2))
    # batidas vazias demais: grade rápida demais
    k = np.round(pos).astype(int)
    perto = k[np.abs(pos - k) * passo < .09]
    dentro = (np.arange(len(b)) >= pos.min() - .5) & (np.arange(len(b)) <= pos.max() + .5)
    cheias = len(set(perto.tolist())) / max(1, dentro.sum())
    return float((nota * w).sum() / w.sum() * (.55 + .45 * cheias))


def andamento(at, silabas, dur, div):
    """Andamento que melhor explica os ataques em janelas curtas, cada uma com a sua fase.

    Janelas toleram cantor que respira ou atrasa no meio; as sílabas são mais firmes do que as notas.
    """
    qs = np.arange(36 if div % 3 == 0 else 50, 100 if div % 3 == 0 else 150, 1.0)
    jan = 14.0 if dur >= 21 else dur
    total = np.zeros(len(qs))
    for lista, peso in ((at, 1.0), (silabas, 1.5)):
        v = []
        for q in qs:
            T, n = 60 / q, []
            for a in np.arange(0, max(1e-3, dur - jan / 2), jan):
                dentro = [x for x in lista if a <= x[0] < a + jan]
                if len(dentro) > 4:
                    n.append(max(explica(np.arange(a + f, a + jan + T, T), dentro, div) for f in np.arange(0, T, .03)))
            v.append(np.mean(n) if n else 0)
        v = np.array(v)
        if v.any():
            total += peso * (v - np.polyval(np.polyfit(qs, v, 2), qs))     # tira a vantagem natural das grades rápidas
    alvo = 56 if div % 3 == 0 else 80
    total -= .05 * (np.log(qs / alvo) / .45) ** 2
    i = int(total.argmax())
    longe = np.abs(qs - qs[i]) > 4
    return float(qs[i]), float(total[i] - total[longe].max())


def pelas_notas(at, dur, bpm, div, por):
    """Pulso procurado nos ataques das próprias vozes. Serve para canto sem instrumentos."""
    if len(at) < 6:
        return None
    alvo = bpm or (56 if div % 3 == 0 else 80)
    larg = .07 if bpm else .45
    melhor = (-1, None)
    for q in np.exp(np.linspace(np.log(alvo) - 2 * larg, np.log(alvo) + 2 * larg, 45 if bpm else 160)):
        if not 30 <= q <= 200:
            continue
        T = 60 / q
        antes = np.exp(-.5 * (np.log(q / alvo) / larg) ** 2)
        for f in np.arange(0, T, .025):
            b = np.arange(f, dur + T, T)
            v = explica(b, at, div) * (.5 + .5 * antes)
            if v > melhor[0]:
                melhor = (v, b)
    b = melhor[1]
    if b is None:
        return None
    # deixa cada batida se ajustar ao cantor, sem correr nem arrastar de repente
    t, e = _envelope(at, dur + 2)
    e = e / (np.percentile(e[e > .01], 90) + 1e-9) if (e > .01).any() else e
    T = b[1] - b[0]
    des = np.arange(-.3, .301, .02) * T
    ganho = np.interp(b[:, None] + des[None], t, np.minimum(e, 1.5))
    custo = 30 * ((des[:, None] - des[None, :]) / T) ** 2
    ac, vol = ganho[0].copy(), []
    for k in range(1, len(b)):
        m = ac[:, None] - custo
        vol.append(m.argmax(0)); ac = m.max(0) + ganho[k] - .8 * np.abs(des / T)
    j = int(ac.argmax()); cam = [j]
    for v in reversed(vol):
        j = int(v[j]); cam.append(j)
    novo = b + des[np.array(cam[::-1])]
    return novo if explica(novo, at, div) >= explica(b, at, div) else b


def _regular(b):
    """Tira batidas repetidas e preenche buracos."""
    b = np.sort(np.asarray(b, float))
    if len(b) < 3:
        return b
    m = np.median(np.diff(b))
    limpa = [b[0]]
    for t in b[1:]:
        if t - limpa[-1] < .6 * m:
            continue
        falta = int(round((t - limpa[-1]) / m))
        for k in range(1, falta):
            limpa.append(limpa[-1] + (t - limpa[-1]) / (falta - k + 1))
        limpa.append(t)
    return np.array(limpa)


def _corrigir_dobro(b, bpm):
    """O andamento informado decide entre metade, normal e dobro."""
    atual = 60 / np.median(np.diff(b))
    if atual / bpm > 1.5:
        return b[::2] if round(atual / bpm) == 2 else b
    if bpm / atual > 1.5:
        return np.interp(np.arange(0, len(b) - .5, .5), np.arange(len(b)), b)
    return b


def _fase(b, por, notas, fortes):
    """Qual batida é o "1". notas: [(instante, duração, é a voz mais grave, nota)]; fortes: palpites do Beat This!."""
    if por == 1:
        return 0, 1.0
    v, h = np.zeros(por), np.zeros(por)
    ini, ult = min(n[0] for n in notas), max(n[0] for n in notas)
    croma = np.zeros((len(b), 12))
    for t, d, grave, p in notas:
        k = int(np.argmin(np.abs(b - t)))
        if abs(b[k] - t) < .12:
            v[k % por] += min(d, 2.5) * (1.6 if grave else 1) * (2 if t > ult - .15 else 1) * (1.5 if t < ini + .15 else 1)
        for k in range(len(b) - 1):
            j = min(t + d, b[k + 1]) - max(t, b[k])
            if j > 0:
                croma[k, p % 12] += j * (1.5 if grave else 1)
    c = croma / (np.linalg.norm(croma, axis=1, keepdims=True) + 1e-9)
    # a harmonia costuma trocar no "1"
    conta = np.zeros(por)
    for k in range(1, len(b) - 1):
        if croma[k].any() and croma[k - 1].any():
            h[k % por] += 1 - float(c[k] @ c[k - 1]); conta[k % por] += 1
    h = h / np.maximum(conta, 1)
    v = v / (v.sum() + 1e-9) + (1.3 * h / h.sum() if h.sum() > 0 else 0)
    if len(fortes):
        f = np.bincount([int(np.argmin(np.abs(b - x))) % por for x in fortes], minlength=por).astype(float)
        v = v + 3 * f / f.sum()
    o = np.sort(v)[::-1]
    return int(v.argmax()), float(np.clip((o[0] - o[1]) / (o[0] + 1e-9) * 2.5, 0, 1))


def montar(dur, formula, notas, bpm=0.0, tempo1=None, detectado=None, fixo=False, instrumental=True, silabas=()):
    """notas: [(instante, duração, é grave, MIDI)] ouvidas nas vozes. Tempos em segundos do trecho."""
    form, por, div = ler_formula(formula)
    juntas = {}
    for t, d, g, _ in sorted(notas):       # vozes que atacam juntas somam peso
        k = next((q for q in juntas if abs(q - t) < .06), t)
        juntas[k] = juntas.get(k, 0) + min(1.5, .5 + d)
    at = [(t, w ** .8) for t, w in juntas.items()]
    ops = []
    if detectado and len(detectado["batidas"]) >= 6:
        b = _regular(detectado["batidas"])
        if bpm:
            b = _corrigir_dobro(b, bpm)
        ok = not bpm or abs(np.log2(60 / np.median(np.diff(b)) / bpm)) < .12
        if ok:
            ops.append((explica(b, at, div) + (.25 if instrumental else .05), b, "Beat This!"))
    b = pelas_notas(at, dur, bpm or andamento(at, list(silabas), dur, div)[0], div, por)
    if b is not None:
        ops.append((explica(b, at, div), b, "ataques das vozes"))
    fixado = None
    if fixo and bpm:
        T = 60 / bpm
        f = max(np.arange(0, T, .01), key=lambda f: explica(np.arange(f, dur + T, T), at, div))
        fixado = np.arange(f, dur + T, T)
    if fixado is not None:
        nota, b, fonte = 1.0, fixado, "andamento informado"
    elif ops:
        nota, b, fonte = max(ops, key=lambda o: o[0])
    else:
        nota, b, fonte = 0.0, np.arange(0, dur + 1, 60 / (bpm or 80)), "andamento suposto"
    fortes = [x for x in detectado["fortes"]] if detectado and fonte == "Beat This!" else []
    # os cantores costumam atrasar um pouco em relação ao pulso
    if fonte == "Beat This!" and len(at) > 5:
        d = [t - b[int(np.argmin(np.abs(b - t)))] for t, _ in at]
        d = [x for x in d if abs(x) < .1]
        if len(d) > 5:
            b = b + float(np.clip(np.median(d), -.03, .05))
    if tempo1 is not None:            # encaixa uma batida exatamente no instante informado
        k = int(np.argmin(np.abs(b - tempo1)))
        if fixo:
            b = b + (tempo1 - b[k])
        fase, certeza = k % por, 1.0
        if abs(b[k] - tempo1) > .3 * np.median(np.diff(b)):
            b = b + (tempo1 - b[k])
    else:
        fase, certeza = _fase(b, por, notas, fortes)
    # estende a grade para cobrir o trecho todo, em compassos completos
    m0, m1 = np.median(np.diff(b[:9])), np.median(np.diff(b[-9:]))
    antes = max(0, int(np.ceil((b[0] - .05) / m0)))
    b = np.concatenate([b[0] - m0 * np.arange(antes, 0, -1), b])
    fase = (fase + antes) % por
    if fase:
        extra = por - fase
        b = np.concatenate([b[0] - m0 * np.arange(extra, 0, -1), b])
    while b[-1] < dur or (len(b) - 1) % por:
        b = np.append(b, b[-1] + m1)
    return Grade(b, por, div, form, fonte, min(certeza, 1.0))
