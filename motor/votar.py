"""Junta os ouvidos e decide o que cada voz canta.

Cada ouvido entrega, para cada instante e cada nota, uma opinião. As opiniões viram um placar
(positivo = a nota soa, negativo = não soa). Depois, em vez de decidir nota por nota, procura-se o
caminho mais provável para todas as vozes ao mesmo tempo (Viterbi): notas que os ouvidos confirmam,
vozes sem se cruzar, poucos saltos e mudanças de preferência nos tempos fortes.
"""
import itertools
from dataclasses import dataclass, field
import numpy as np

NN = 88           # notas do piano; a coluna 0 é o lá mais grave (MIDI 21)
BASE = 21
PAUSA = NN


@dataclass
class NotaVoz:
    ini: int              # célula inicial
    fim: int              # célula final (não incluída)
    midi: int
    certeza: float = 1.0  # 0 a 1
    apoio: dict = field(default_factory=dict)     # ouvido -> fração da nota em que ele concorda
    outra: int = 0        # segunda opção (MIDI), 0 = nenhuma
    travada: bool = False
    dobrada: bool = False  # mesma nota de outra voz


def placar_basicpitch(ativ):
    """Ativação 0..1 -> chance em logaritmo. Curva ajustada com gravações reais de coro."""
    s = np.clip(PESO["a_bp"] * (ativ - PESO["m_bp"]), -2.2, 3.0)
    # harmônicos de uma voz mais grave parecem notas agudas: oitava, duodécima, duas oitavas...
    grave = np.zeros_like(ativ)
    for iv, w in ((12, 1), (19, .9), (24, .9), (28, .7)):
        grave[:, iv:] = np.maximum(grave[:, iv:], w * ativ[:, :-iv])
    s = s - PESO["fantasma"] * np.clip((.8 * grave - ativ) / .2, 0, 1) * (grave > .3)
    s[:, 84 - BASE:] -= .8           # acima do dó agudo quase nunca é voz de verdade
    return s


PESO = dict(a_bp=9.0, m_bp=.29, sim=2.2, nao=-1.3,      # cada ouvido
            muda=1.3, salto=.07, pausa=.9, dobra=.5, dobra2=1.3, silencio=.55, sobra=.35,
            extensao=.12, mesmo_cantor=.5, escala=.35, acorde=.35, fantasma=1.2,
            veto=-1.0)      # com mais de um ouvido, o silêncio do Basic Pitch não derruba nota que outro ouviu


def placar_notas(rolo):
    """Ouvidos que respondem sim ou não (rolo 0..1 = fração de concordância)."""
    return PESO["nao"] + (PESO["sim"] - PESO["nao"]) * rolo


def por_celula(rolo, tempos, bordas):
    """Média do rolo (quadros x 88) dentro de cada célula; o começo pesa menos (portamento)."""
    fps_i = np.searchsorted(tempos, bordas)
    acum = np.vstack([np.zeros(rolo.shape[1]), np.cumsum(rolo, 0)])
    saida = np.zeros((len(bordas) - 1, rolo.shape[1]))
    for c in range(len(bordas) - 1):
        a, b = fps_i[c], fps_i[c + 1]
        if b <= a:
            saida[c] = rolo[min(a, len(rolo) - 1)]
        else:
            a2 = a + int(.15 * (b - a))
            saida[c] = (acum[b] - acum[a2]) / max(1, b - a2)
    return saida


def _estados(cands, placar, n, travas, alvo, limite=420):
    """Todas as distribuições possíveis dos candidatos entre as n vozes, da aguda para a grave."""
    P = PESO
    livres = [v for v in range(n) if travas[v] is None]
    opcoes = []
    for v in range(n):
        opcoes.append([travas[v]] if travas[v] is not None else list(cands) + [PAUSA])
    est, nota = [], []

    def anda(v, atual, teto, soma):
        if v == n:
            soa = [p for p in atual if p != PAUSA]
            extras = len(soa) - len(set(soa))
            s = soma - (P["dobra"] if extras == 1 else P["dobra2"] * extras)
            if soa:         # cobra silêncio só até o número de vozes que canta nesta parte
                s -= P["silencio"] * max(0, alvo - len(soa)) + P["sobra"] * max(0, len(soa) - alvo)
            est.append(tuple(atual)); nota.append(s)
            return
        for p in opcoes[v]:
            if p == PAUSA:
                anda(v + 1, atual + [p], teto, soma)
            elif p <= teto or travas[v] is not None:
                ganho = 0.0 if p in atual else placar[p]
                anda(v + 1, atual + [p], min(teto, p), soma + ganho)
    anda(0, [], NN, 0.0)
    est, nota = np.array(est, np.int16), np.array(nota, np.float32)
    if len(est) > limite:
        k = np.argpartition(-nota, limite)[:limite]
        est, nota = est[k], nota[k]
    return est, nota


def decodificar(placar, n, peso_tempo, duracao, ataques=None, bonus=None, travas=None, k=8, alvo=None):
    """placar: células x 88. Devolve células x n com o índice da nota (ou PAUSA)."""
    P = PESO
    C = len(placar)
    i = np.arange(NN + 1)
    dif = np.abs(i[:, None] - i[None, :]).astype(np.float32)
    troca = -(P["muda"] + P["salto"] * np.minimum(dif, 14))
    np.fill_diagonal(troca, 0)
    troca[PAUSA, :] = troca[:, PAUSA] = -P["pausa"]
    troca[PAUSA, PAUSA] = 0
    ant, melhor, volta, todos = None, None, [], []
    for c in range(C):
        ordem = np.argsort(-placar[c])[:k]
        cands = sorted([int(p) for p in ordem if placar[c][p] > -.9], reverse=True)
        tr = travas[c] if travas is not None else [None] * n
        est, em = _estados(cands, placar[c], n, tr, n if alvo is None else alvo[c])
        em = em * duracao[c]
        if bonus is not None:
            for v in range(n):
                em = em + bonus[v][c][est[:, v]] * duracao[c]
        if ant is None:
            total, ptr = em, None
        else:
            t = np.zeros((len(ant), len(est)), np.float32)
            for v in range(n):
                t += troca[np.ix_(ant[:, v], est[:, v])]
            t = t * peso_tempo[c] + melhor[:, None]
            ptr = t.argmax(0)
            total = t[ptr, np.arange(len(est))] + em
        volta.append(ptr); todos.append(est)
        ant, melhor = est, total
    j = int(melhor.argmax())
    saida = np.zeros((C, n), int)
    for c in range(C - 1, -1, -1):
        saida[c] = todos[c][j]
        if volta[c] is not None:
            j = int(volta[c][j])
    return saida


def pautas_fixas(caminho, partes, n):
    """Onde cantam menos vozes do que pautas, escolhe quais pautas usar e fica nelas até a parte acabar.

    partes: [(célula inicial, célula final, vozes, nomes de nota diferentes)]. A regra só é firme onde há uma
    melodia só (solo ou dobrada em oitava); com mais notas, a contagem pode errar para menos.
    """
    C = len(caminho)
    b = [np.zeros((C, NN + 1), np.float32) for _ in range(n)]
    cheias = np.zeros(C, bool)
    maior = max((k for _, _, k, _ in partes), default=0)
    for i, j, k, dif in partes:
        cheias[i:j] = k >= min(n, maior)
    centro = []
    for v in range(n):
        x = caminho[cheias, v]; x = x[x != PAUSA]
        centro.append(float(np.median(x)) if len(x) > 8 else None)
    if any(c is None for c in centro):
        return b
    for i, j, k, dif in partes:
        if not 0 < k < n:
            continue
        linhas = [[] for _ in range(k)]       # linha 0 = a mais aguda
        for c in range(i, j):
            x = sorted({p for p in caminho[c] if p != PAUSA}, reverse=True)
            if len(x) == k:
                for q, p in zip(linhas, x):
                    q.append(p)
        if min(len(q) for q in linhas) < 4:
            continue
        med = [np.median(q) for q in linhas]
        donos = min(itertools.combinations(range(n), k), key=lambda d: sum(abs(centro[v] - m) for v, m in zip(d, med)))
        for v in range(n):
            if v not in donos:
                b[v][i:j, :NN] -= 1.6 if dif == 1 else .15
    return b


def bonus_vozes(caminho, n, cantores=None):
    """Depois da primeira passada: cada voz prefere a própria região e o mesmo cantor."""
    P = PESO
    C = len(caminho)
    b = [np.zeros((C, NN + 1), np.float32) for _ in range(n)]
    for v in range(n):
        x = caminho[:, v]; x = x[x != PAUSA]
        if len(x) < 4:
            continue
        centro = np.median(x)
        fora = np.maximum(0, np.abs(np.arange(NN) - centro) - 6)
        b[v][:, :NN] -= P["extensao"] * np.minimum(fora, 12)
    if cantores is not None and len(cantores):
        # cantores: lista de (células x 88) por cantor separado
        acordo = np.array([[sum(cantores[s][c][caminho[c, v]] for c in range(C) if caminho[c, v] != PAUSA)
                            for s in range(len(cantores))] for v in range(n)])
        for v in range(n):
            s = int(acordo[v].argmax())
            if acordo[v][s] > 0:
                b[v][:, :NN] += P["mesmo_cantor"] * cantores[s]
    return b
