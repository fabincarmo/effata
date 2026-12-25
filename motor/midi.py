"""Lê um MIDI do MuScriptor (o do site ou o do computador) para servir de segundo ouvido."""
import struct
from pathlib import Path
import numpy as np


def _trilha(d):
    """Eventos de uma trilha: [(tique, tipo, dados)]."""
    i, t, status, ev = 0, 0, 0, []

    def numero(i):
        v = 0
        while True:
            b = d[i]; i += 1
            v = v << 7 | b & 127
            if b < 128:
                return v, i
    while i < len(d):
        dt, i = numero(i)
        t += dt
        if d[i] >= 128:
            status = d[i]; i += 1
        if status == 255:
            tipo = d[i]; n, i = numero(i + 1)
            ev.append((t, "meta", (tipo, bytes(d[i:i + n])))); i += n
        elif status in (240, 247):
            n, i = numero(i); i += n
        else:
            n = 1 if status >> 4 in (12, 13) else 2
            ev.append((t, status, bytes(d[i:i + n]))); i += n
    return ev


def ler(arq):
    """{"notas": [[início, fim, MIDI]], "batidas": [...], "fortes": [...]}, em segundos do áudio enviado ao MuScriptor."""
    d = Path(arq).read_bytes()
    if d[:4] != b"MThd":
        raise SystemExit(f"{Path(arq).name} não é um arquivo MIDI.")
    _, _, tpb = struct.unpack(">HHH", d[8:14])
    if tpb & 0x8000:
        raise SystemExit(f"{Path(arq).name} usa um formato de tempo que não conheço. Exporte o MIDI de novo.")
    i, trilhas = 14, []
    while i + 8 <= len(d):
        n = struct.unpack(">I", d[i + 4:i + 8])[0]
        if d[i:i + 4] == b"MTrk":
            trilhas.append(_trilha(d[i + 8:i + 8 + n]))
        i += 8 + n
    tempos, desloc, formula, do_muscriptor = {0: 500000}, 0.0, (4, 4), False
    for tr in trilhas:
        for t, k, x in tr:
            if k != "meta":
                continue
            if x[0] == 0x51:
                tempos[t] = int.from_bytes(x[1], "big")
            elif x[0] == 0x58 and t == 0:
                formula = (x[1][0], 2 ** x[1][1])
            elif x[0] == 6 and x[1].startswith(b"muscriptor:"):
                do_muscriptor = True
                if b"bar_offset=" in x[1]:       # atraso posto para o compasso começar na barra
                    desloc = float(x[1].split(b"=")[1])
    pos = sorted(tempos)
    acum = [0.0]
    for a, b in zip(pos, pos[1:]):
        acum.append(acum[-1] + (b - a) * tempos[a] / tpb / 1e6)

    def seg(t):
        k = int(np.searchsorted(pos, t, side="right")) - 1
        return acum[k] + (t - pos[k]) * tempos[pos[k]] / tpb / 1e6 - desloc
    partes = []
    for tr in trilhas:
        nome = " ".join(x[1].decode("latin1") for _, k, x in tr if k == "meta" and x[0] == 3).lower()
        abertas, notas, prog = {}, [], None
        for t, k, x in tr:
            if k == "meta" or k & 15 == 9:
                continue
            if k >> 4 == 12:
                prog = x[0]
            elif k >> 4 == 9 and x[1]:
                abertas.setdefault(x[0], []).append(t)
            elif k >> 4 in (8, 9) and abertas.get(x[0]):
                notas.append([seg(abertas[x[0]].pop(0)), seg(t), int(x[0])])
        if notas:
            partes.append((any(p in nome for p in ("voice", "voz", "choir", "vocal")) or prog in (52, 53, 54, 85, 91), notas))
    if not partes:
        raise SystemExit(f"{Path(arq).name} não tem notas.")
    voz = [n for v, ns in partes if v for n in ns] or [n for _, ns in partes for n in ns]
    r = {"notas": sorted(voz), "batidas": [], "fortes": []}
    if do_muscriptor and len(tempos) > 2:        # o andamento veio do detector de pulso, não é inventado
        fim = max(n[1] for n in voz) + desloc
        k = 0
        while seg(k * tpb) + desloc <= fim:
            r["batidas"].append(seg(k * tpb))
            if k % max(1, round(formula[0] * 4 / formula[1])) == 0:
                r["fortes"].append(seg(k * tpb))
            k += 1
    return r


def encaixar(notas, ativ, fps, de):
    """O MIDI pode ser da música toda ou só do trecho. Devolve quanto somar aos tempos para casar com o áudio."""
    n = int(len(ativ) / fps / .05)
    a = ativ[np.minimum((np.arange(n) * .05 * fps).astype(int), len(ativ) - 1)] > .3
    m = int(max(x[1] for x in notas) / .05) + 2
    b = np.zeros((m, 88), bool)
    for i, f, p in notas:
        if 21 <= p < 109:
            b[max(0, int(i / .05)):int(f / .05), p - 21] = 1

    def nota(s):          # s: células a somar ao MIDI
        i0, i1 = max(0, s), min(n, m + s)
        if i1 - i0 < 20:
            return 0.0
        return float((a[i0:i1] & b[i0 - s:i1 - s]).sum() / (a.sum() + 1))
    base = round(-de / .05)
    perto = max(range(base - 6, base + 7), key=nota)
    melhor = max([*range(-m, n, 4)], key=nota)
    melhor = max(range(melhor - 4, melhor + 5), key=nota)
    s = perto if nota(perto) >= .75 * nota(melhor) else melhor
    return s * .05, nota(s)
