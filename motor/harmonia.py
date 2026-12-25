"""Tom, acordes e afinação."""
import numpy as np

MAIOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MENOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
NOMES = {"do": 0, "re": 2, "mi": 4, "fa": 5, "sol": 7, "la": 9, "si": 11,
         "c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}
# quintas de cada tônica, escolhendo a armadura com menos acidentes
QUINTAS_MAIOR = {0: 0, 7: 1, 2: 2, 9: 3, 4: 4, 11: 5, 6: 6, 5: -1, 10: -2, 3: -3, 8: -4, 1: -5}
PT = {0: "Dó", 1: "Dó#", 2: "Ré", 3: "Mib", 4: "Mi", 5: "Fá", 6: "Fá#", 7: "Sol", 8: "Láb", 9: "Lá", 10: "Sib", 11: "Si"}


def ler_tom(texto):
    """"Sol maior", "Mi bemol", "Am", "F#m", "Bb" -> (tônica, "maior"/"menor")."""
    import re, unicodedata
    t = "".join(c for c in unicodedata.normalize("NFD", texto.strip()) if not unicodedata.combining(c))
    m = re.match(r"(?i)(do|re|mi|fa|sol|la|si|[a-g])\s*(#|b(?![a-z])|sustenido|bemol)?\s*(.*)$", t)
    if not m:
        raise SystemExit(f'Não entendi o tom "{texto}". Exemplos: "Sol maior", "Mi menor", "Bb", "F#m".')
    nota, ac, resto = m.group(1).lower(), (m.group(2) or "").lower(), m.group(3).strip().lower()
    ton = (NOMES[nota] + {"": 0, "#": 1, "sustenido": 1, "b": -1, "bemol": -1}[ac]) % 12
    if resto in ("", "maior", "major", "maj"):
        return ton, "maior"
    if resto in ("m", "menor", "minor", "min"):
        return ton, "menor"
    raise SystemExit(f'Não entendi o tom "{texto}". Exemplos: "Sol maior", "Mi menor", "Bb", "F#m".')


def achar_tom(peso):
    """peso: 12 valores (quanto cada nota soa)."""
    p = peso - peso.mean()
    melhor = []
    for modo, perfil in (("maior", MAIOR), ("menor", MENOR)):
        q = perfil - perfil.mean()
        for t in range(12):
            r = np.roll(q, t)
            melhor.append((float((p * r).sum() / (np.linalg.norm(p) * np.linalg.norm(r) + 1e-9)), t, modo))
    melhor.sort(reverse=True)
    return melhor[0][1], melhor[0][2], melhor[0][0] - melhor[1][0]


def achar_tons(peso, inicio=None):
    """peso: compassos x 12. Um tom por compasso; só muda se a mudança se sustentar. inicio: tom informado."""
    lista = [(t, m) for m in ("maior", "menor") for t in range(12)]
    perfis = np.array([np.roll((MAIOR if m == "maior" else MENOR) - (MAIOR if m == "maior" else MENOR).mean(), t) for t, m in lista])
    perfis /= np.linalg.norm(perfis, axis=1, keepdims=True)
    suave = np.array([peso[max(0, i - 1):i + 2].sum(0) for i in range(len(peso))])
    p = suave - suave.mean(1, keepdims=True)
    s = p @ perfis.T / (np.linalg.norm(p, axis=1, keepdims=True) + 1e-9)
    s = s * np.minimum(1, suave.sum(1, keepdims=True) / (np.median(suave.sum(1)) + 1e-9))     # compasso com poucas notas opina pouco
    ac = s[0].copy()
    if inicio is not None:
        ac[[i for i, x in enumerate(lista) if x != inicio]] -= 4
    volta, custo = [], 1.6 if inicio is None else 2.2
    # modular mantendo o modo é bem mais comum, e subir meio tom ou um tom é a modulação típica de canção
    extra = np.array([[(.9 if a // 12 != b // 12 else 0) + (0 if (b - a) % 12 in (1, 2) else .8) for b in range(24)] for a in range(24)])
    for i in range(1, len(s)):
        tudo = ac[:, None] - custo - extra
        orig = tudo.argmax(0)
        troca = tudo[orig, np.arange(24)]
        volta.append(np.where(ac >= troca, np.arange(24), orig))
        ac = np.maximum(ac, troca) + s[i]
    j = int(ac.argmax()); cam = [j]
    for v in reversed(volta):
        j = int(v[j]); cam.append(j)
    tons = [lista[j] for j in cam[::-1]]
    for i in range(1, len(tons)):          # relativo (mesma armadura) não conta como mudança
        if quintas(tons[i]) == quintas(tons[i - 1]):
            tons[i] = tons[i - 1]
    return tons


def quintas(tom):
    t, modo = tom
    return QUINTAS_MAIOR[t if modo == "maior" else (t + 3) % 12]


def escala(tom):
    t, modo = tom
    graus = (0, 2, 4, 5, 7, 9, 11) if modo == "maior" else (0, 2, 3, 5, 7, 8, 10, 11)
    e = np.zeros(12)
    e[[(t + g) % 12 for g in graus]] = 1
    return e


def nome_tom(tom):
    q, t = quintas(tom), tom[0]
    sus = {1: "Dó sustenido", 3: "Ré sustenido", 6: "Fá sustenido", 8: "Sol sustenido", 10: "Lá sustenido"}
    bem = {1: "Ré bemol", 3: "Mi bemol", 6: "Sol bemol", 8: "Lá bemol", 10: "Si bemol"}
    return (sus if q > 0 else bem).get(t, PT[t]) + " " + tom[1]


def soletrar(midi, q):
    """MIDI -> (letra, alteração, oitava), escolhendo # ou b pela armadura (linha de quintas)."""
    centro = q + 2                              # centro da escala na linha de quintas (dó maior: ré)
    k = min((n for n in range(-12, 20) if (n * 7) % 12 == midi % 12), key=lambda n: (abs(n - centro), -n if q > 0 else n))
    letra = "FCGDAEB"[(k + 1) % 7]
    alt = (k + 1) // 7
    return letra, alt, (midi - alt) // 12 - 1


TIPOS = {"": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "m7": (0, 3, 7, 10), "7M": (0, 4, 7, 11),
         "4": (0, 5, 7), "°": (0, 3, 6), "m7(b5)": (0, 3, 6, 10)}
CUSTO = {"": 0, "m": 0, "7": .05, "m7": .05, "7M": .09, "4": .08, "°": .1, "m7(b5)": .1}


def achar_acordes(croma, baixo, esc):
    """croma, baixo e esc (escala do tom): trechos x 12. Devolve [(tônica, tipo) ou None] com Viterbi."""
    nomes, mol = [], []
    for t in range(12):
        for n, g in TIPOS.items():
            v = np.zeros(12)
            v[[(t + i) % 12 for i in g]] = (1, .9, .8, .6)[:len(g)]
            nomes.append((t, n)); mol.append(v / np.linalg.norm(v))
    mol = np.array(mol)
    c = croma / (np.linalg.norm(croma, axis=1, keepdims=True) + 1e-9)
    b = baixo / (baixo.max(1, keepdims=True) + 1e-9)
    s = c @ mol.T
    for j, (t, n) in enumerate(nomes):
        # baixo na tônica é o mais comum, mas na terça ou na quinta também combina
        s[:, j] += .12 * b[:, t] + .08 * np.maximum(b[:, (t + TIPOS[n][1]) % 12], b[:, (t + TIPOS[n][2]) % 12]) - CUSTO[n] - .04 * sum(1 - esc[:, (t + i) % 12] for i in TIPOS[n])
    acum, volta = s[0].copy(), []
    for i in range(1, len(s)):
        troca = acum.max() - .12
        volta.append(np.where(acum >= troca, np.arange(len(nomes)), int(acum.argmax())))
        acum = np.maximum(acum, troca) + s[i]
    j = int(acum.argmax()); cam = [j]
    for v in reversed(volta):
        j = int(v[j]); cam.append(j)
    cam.reverse()
    return [nomes[j] if croma[i].sum() > 1e-6 else None for i, j in enumerate(cam)]


def baixos(acordes, vozes, banda=None):
    """Nota do baixo de cada trecho, quando não é a tônica: 5 para D/F# (0 a 11), ou None.

    vozes: por trecho, {nota MIDI: fração do trecho em que ela é a mais grave de um acorde cantado}.
    banda: por trecho, 12 valores com a força de cada nota na região grave dos instrumentos.
    Só conta nota do próprio acorde (terça, quinta ou sétima); nota de passagem não vira inversão.
    """
    saida = []
    for i, a in enumerate(acordes):
        b = None
        if a:
            notas = [(a[0] + g) % 12 for g in TIPOS[a[1]]]
            g = banda[i] if banda is not None else None
            if g is not None and g.max() > 1e-6:
                o = np.sort(g)[::-1]
                if o[0] > 1.35 * o[1]:          # baixo claro, sem empate
                    b = int(g.argmax())
            elif vozes[i]:
                p, f = max(vozes[i].items(), key=lambda x: x[1])
                if f >= .6:
                    b = p % 12
            if b not in notas:
                b = None
        saida.append(b if a and b != a[0] else None)
    return saida


def desvio_afinacao(contorno, primeira=21):
    """Quantos semitons (-0,5 a 0,5) a gravação está fora do lá 440, pelo contorno do Basic Pitch."""
    p = np.maximum(contorno - .3, 0)
    # pico de cada quadro, refinado com os vizinhos (3 colunas por semitom)
    meio, esq, dir_ = p[:, 1:-1], p[:, :-2], p[:, 2:]
    pico = (meio > 0) & (meio >= esq) & (meio > dir_)
    if pico.sum() < 30:
        return 0.0
    i, j = np.nonzero(pico)
    a, m, d = esq[i, j], meio[i, j], dir_[i, j]
    pos = (j + 1 + (d - a) / (a + m + d)) / 3 - 1 / 3   # a coluna central de cada semitom é a afinada
    return float(np.angle((m * np.exp(2j * np.pi * pos)).sum()) / 2 / np.pi)
