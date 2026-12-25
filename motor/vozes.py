"""Quantas vozes são, como se chamam, e como as células viram notas."""
import itertools
import numpy as np
from .votar import BASE, NN, PAUSA, PESO, NotaVoz

# nome, abreviatura, tipo usado pelo Coral Estúdio, centro típico (MIDI), clave (sinal, linha, oitava)
TIPOS = {"S": ("Soprano", "S.", 70, ("G", 2, 0)), "M": ("Mezzo", "M.", 67, ("G", 2, 0)),
         "A": ("Contralto", "A.", 64, ("G", 2, 0)), "T": ("Tenor", "T.", 58, ("G", 2, -1)),
         "R": ("Barítono", "Bar.", 54, ("F", 4, 0)), "B": ("Baixo", "B.", 49, ("F", 4, 0))}
FORMACOES = {1: ["S", "A", "T", "B"], 2: ["SA", "ST", "AT", "TB", "SB", "TT", "SS", "AB"],
             3: ["SAT", "SAB", "SSA", "SMA", "TTB", "TRB", "ATB"],
             4: ["SATB", "SSAA", "SMAT", "TTRB", "TTBB", "SAAT", "ATTB", "SATT"],
             5: ["SSATB", "SAATB", "SATTB", "SATRB", "SMATB"], 6: ["SSAATB", "SSATTB", "SAATTB", "SSATBB", "SAATBB"]}


def ler_vozes(texto):
    """"4", "SATB", "auto" -> (quantidade ou 0, formação ou "")."""
    t = str(texto).strip().upper()
    if t in ("", "AUTO", "0"):
        return 0, ""
    if t.isdigit() and 1 <= int(t) <= 6:
        return int(t), ""
    if t and len(t) <= 6 and all(c in TIPOS for c in t):
        return len(t), t
    raise SystemExit(f'Não entendi --vozes {texto}. Use um número (3), uma formação (SATB, SAB, TTB) ou auto. '
                     "Letras: S soprano, M mezzo, A contralto, T tenor, R barítono, B baixo.")


def nomear(notas_por_voz, formacao=""):
    med = [np.median(np.repeat([n.midi for n in v], [n.fim - n.ini for n in v])) if v else None for v in notas_por_voz]
    n = len(med)
    if not formacao:
        def erro(f):
            return sum(abs(m - TIPOS[c][2]) for m, c in zip(med, f) if m is not None)
        # as formações mais comuns vêm primeiro e ganham na dúvida
        formacao = min(FORMACOES[n], key=lambda f: erro(f) + min(8, 4 * FORMACOES[n].index(f)))
    saida, conta = [], {}
    for c in formacao:
        conta[c] = conta.get(c, 0) + 1
        nome, ab, _, clave = TIPOS[c]
        if formacao.count(c) > 1:
            nome, ab = f"{nome} {conta[c]}", f"{ab[:-1]}{conta[c]}."
        saida.append(dict(tipo=c, nome=nome, abrev=ab, clave=clave))
    return saida


def em_notas(caminho, ataques, celula_seg=.125, limiar=.5):
    """Células -> notas. Mesma altura vira nota repetida quando há começo de sílaba no meio.

    ataques: (ataque de cada nota, começo de sílaba no conjunto), por célula.
    """
    por_nota, geral = ataques
    C, n = caminho.shape
    # só conta como repetida depois de um tempinho: antes disso é o ataque da própria nota
    minimo = max(1, int(np.ceil(.17 / celula_seg)))
    vozes = []
    for v in range(n):
        notas, i = [], 0
        while i < C:
            p = caminho[i, v]
            j = i + 1
            while j < C and caminho[j, v] == p:
                if p != PAUSA and j - i >= minimo and geral[j] >= limiar and por_nota[j][p] >= .25 \
                        and geral[j] >= geral[j - 1]:
                    break
                j += 1
            if p != PAUSA:
                notas.append(NotaVoz(i, j, int(p) + BASE))
            i = j
        vozes.append(notas)
    return vozes


def alisar(vozes, compasso, tempo, celula_seg):
    """Limpa o ritmo sem mexer nas alturas."""
    for notas in vozes:
        # nota de uma célula no meio de duas iguais: oscilação do cantor
        i = 1
        while i + 1 < len(notas):
            a, b, c = notas[i - 1:i + 2]
            if b.fim - b.ini == 1 and a.midi == c.midi and a.fim == b.ini and b.fim == c.ini and celula_seg < .2:
                a.fim = c.fim
                del notas[i:i + 2]
                continue
            i += 1
        # respiro curto entre notas: a anterior vai até a seguinte
        for a, b in zip(notas, notas[1:]):
            falta = b.ini - a.fim
            if 0 < falta <= max(1, round(.18 / celula_seg)):
                a.fim = b.ini
    # vozes que entram uma célula antes ou depois das outras
    if len(vozes) > 2:
        tot = {}
        for notas in vozes:
            for x in notas:
                tot[x.ini] = tot.get(x.ini, 0) + 1
        for notas in vozes:
            for k, x in enumerate(notas):
                if tot[x.ini] > 1:
                    continue
                for d in (-1, 1):
                    novo = x.ini + d
                    if tot.get(novo, 0) >= 2 and novo < x.fim and (k == 0 or novo > notas[k - 1].ini):
                        if k and notas[k - 1].fim in (x.ini, novo):
                            notas[k - 1].fim = novo
                        elif k and notas[k - 1].fim > novo:
                            continue
                        x.ini = novo
                        break
    return vozes


def avaliar(vozes, placar, apoios):
    """Quanto confiar em cada nota, e qual seria a segunda opção."""
    ocup = {}
    for v, notas in enumerate(vozes):
        for x in notas:
            for c in range(x.ini, x.fim):
                ocup.setdefault(c, []).append((v, x.midi - BASE))
    for v, notas in enumerate(vozes):
        for x in notas:
            p, cs = x.midi - BASE, range(x.ini, x.fim)
            media = placar[x.ini:x.fim].mean(0)
            x.apoio = {k: float(r[x.ini:x.fim, p].mean()) for k, r in apoios.items()}
            usados = {q for c in cs for w, q in ocup[c] if w != v}
            x.dobrada = np.mean([any(w != v and q == p for w, q in ocup[c]) for c in cs]) > .5
            alt = [(media[q], q) for q in range(max(0, p - 5), min(NN, p + 6)) if q != p and q not in usados]
            alt.append((media[p + 12] - .3, p + 12) if p + 12 < NN and p + 12 not in usados else (-9, p))
            a, q = max(alt)
            x.outra = int(q) + BASE if a > -.9 else 0
            s = media[p]
            x.certeza = float(1 / (1 + np.exp(-(1.1 * s - .7 * max(0.0, a) + .35))))
            if x.dobrada:
                x.certeza = min(x.certeza, .6)
            if x.fim - x.ini == 1:
                x.certeza *= .9
            if x.travada:
                x.certeza, x.outra = 1.0, 0
    return vozes
