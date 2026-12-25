"""Áudios para revisar de ouvido: gravação à esquerda, nota escrita à direita."""
import numpy as np
from . import audio

SR = 44100


def cantar(notas, dur):
    """notas: [(t0, t1, midi)] em segundos. Som simples e afinado, fácil de comparar com a gravação."""
    y = np.zeros(int((dur + 1) * SR), np.float32)
    for t0, t1, midi in notas:
        n = int((t1 - t0) * SR)
        if n < 200 or t0 < 0:
            continue
        t = np.arange(n) / SR
        f = 440 * 2 ** ((midi - 69) / 12)
        fase = 2 * np.pi * f * t
        s = sum(np.sin(k * fase) * a for k, a in ((1, 1), (2, .55), (3, .32), (4, .16), (5, .09), (6, .05)) if k * f < 9000)
        env = np.minimum(1, t / .02) * np.minimum(1, (t[-1] - t) / .05 + 1e-3) * (.75 + .25 * np.exp(-t * 5))
        i = int(t0 * SR)
        y[i:i + n] += (s * env * .22).astype(np.float32)[:len(y) - i]
    return y[:int(dur * SR)]


def nivelar(x, alvo=.12):
    x = np.asarray(x, np.float32)
    ativo = np.abs(x) > .02 * (np.abs(x).max() + 1e-9)
    r = np.sqrt(np.mean(x[ativo] ** 2)) if ativo.any() else 1
    y = x * (alvo / (r + 1e-9))
    pico = np.abs(y).max()
    return y * (.95 / pico) if pico > .95 else y


def gerar(pasta, vocal, vozes, lento=.6):
    """vocal: mono a 44100. vozes: [(nome de arquivo, [(t0, t1, midi)])]."""
    pasta.mkdir(parents=True, exist_ok=True)
    for a in pasta.glob("*.mp3"):
        if not a.name.startswith("separada-"):
            a.unlink()
    dur = len(vocal) / SR
    esq = nivelar(vocal)
    todas = np.zeros(len(vocal), np.float32)
    for nome, notas in vozes:
        s = cantar(notas, dur)
        s = np.pad(s, (0, max(0, len(vocal) - len(s))))[:len(vocal)]
        todas += s
        par = np.stack([esq, nivelar(s, .1)], 1)
        audio.gravar_mp3(pasta / f"{nome}.mp3", par, SR)
        audio.gravar_mp3(pasta / f"{nome}-lento.mp3", par, SR, lento)
    par = np.stack([esq, nivelar(todas)], 1)
    audio.gravar_mp3(pasta / "todas.mp3", par, SR)
    audio.gravar_mp3(pasta / "todas-lento.mp3", par, SR, lento)
    audio.gravar_mp3(pasta / "so-a-partitura.mp3", nivelar(todas), SR)
