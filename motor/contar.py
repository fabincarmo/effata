"""Quantas vozes cantam em cada parte, antes de escrever qualquer nota.

Conta alturas diferentes soando ao mesmo tempo. Vozes em uníssono contam como uma.
Calibrado com trechos reais de 2 a 5 vozes: em janelas de 3 s, acerto exato em cerca de 3 de cada 4, e nunca errou por mais de uma.
"""
import numpy as np

HOP = .1        # uma contagem a cada 0,1 s


def por_instante(ativ, fps, limiar=.33, puro=False):
    """ativ: ativação do Basic Pitch (quadros x 88) -> (alturas, nomes de nota) distintos a cada 0,1 s, sem os harmônicos fantasmas."""
    from scipy.ndimage import uniform_filter1d
    s = uniform_filter1d(ativ, max(3, int(.2 * fps)), axis=0)
    s = s[np.minimum((np.arange(int(len(ativ) / fps / HOP)) * HOP * fps).round().astype(int), len(s) - 1)]
    a = s.copy()
    if puro:                     # notas já decididas por outro ouvido: não há fantasma para tirar
        limiar, s = .5, s * 0
    for iv, w in ((12, 1), (19, .8), (24, .7), (28, .5)):
        a[:, iv:] -= .3 * w * s[:, :-iv] * (s[:, iv:] < .75 * s[:, :-iv])
    b = a > limiar
    # nomes de nota: Dó3 e Dó4 são a mesma melodia dobrada em oitava
    classes = np.zeros((len(b), 12), bool)
    for p in range(b.shape[1]):
        classes[:, p % 12] |= b[:, p]
    return b.sum(1), classes.sum(1)


def nivel(k):
    """Resumo de uma janela: 0 se quase ninguém canta."""
    soa = k[k > 0]
    return 0 if len(soa) < .25 * len(k) else int(round(float(np.percentile(soa, 80))))


def curva(k, janela=3.0):
    """Nível de vozes em volta de cada instante."""
    m = int(janela / HOP / 2)
    n = np.array([nivel(k[max(0, i - m):i + m]) for i in range(len(k))])
    from scipy.signal import medfilt
    return medfilt(n, 21).astype(int) if len(n) > 21 else n


def partes(k, classes=None, menor=3.0):
    """[(início, fim, vozes, nomes de nota diferentes)] em segundos, juntando pedacinhos."""
    n = curva(k)
    p, i = [], 0
    while i < len(n):
        j = i
        while j < len(n) and n[j] == n[i]:
            j += 1
        p.append([i * HOP, j * HOP, int(n[i])]); i = j
    while len(p) > 1:
        d = [b - a for a, b, _ in p]
        i = int(np.argmin(d))
        if d[i] >= menor:
            break
        viz = [q for q in (i - 1, i + 1) if 0 <= q < len(p)]
        q = min(viz, key=lambda q: (abs(p[q][2] - p[i][2]), -d[q]))
        a, b = min(i, q), max(i, q)
        p[a:b + 1] = [[p[a][0], p[b][1], p[q][2]]]
        i = a
        for z in (i, i - 1):         # vizinhos que ficaram iguais viram um só
            if 0 <= z < len(p) - 1 and p[z][2] == p[z + 1][2]:
                p[z:z + 2] = [[p[z][0], p[z + 1][1], p[z][2]]]
    q = classes if classes is not None else k
    return [(a, b, n, nivel(q[round(a / HOP):round(b / HOP)]) if n else 0) for a, b, n in p]


def total(ps):
    """Quantas pautas usar: o maior nível que se sustenta por um tempo razoável."""
    canta = sum(b - a for a, b, n, _ in ps if n)
    for n in range(4, 0, -1):
        if sum(b - a for a, b, q, _ in ps if q >= n) >= max(3.0, min(5.0, .07 * canta)):
            return n
    return 1


def descrever(ps):
    mm = lambda s: f"{int(s) // 60}:{int(s) % 60:02d}"
    def nome(n, c):
        if n < 2:
            return "sem voz" if n == 0 else "1 voz (solo ou uníssono)"
        return "uma melodia só, dobrada em oitava" if c == 1 else f"{n} vozes" + (f" ({c} notas diferentes, o resto em oitava)" if c < n else "")
    return [(f"{mm(a)} a {mm(b)}", nome(n, c)) for a, b, n, c in ps]
