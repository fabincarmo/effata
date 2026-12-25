"""Ouvido 1: Basic Pitch (Spotify), rodando direto no onnxruntime."""
import numpy as np

SR, HOP, JANELA, SOBRA = 22050, 256, 22050 * 2 - 256, 30
FPS = SR / HOP
PRIMEIRA = 21     # nota MIDI da primeira coluna


def ouvir(x, modelo):
    """x mono a 22050 Hz -> (notas, ataques, contorno), quadros x 88 (contorno: x 264)."""
    import onnxruntime as ort
    s = ort.InferenceSession(str(modelo), providers=["CPUExecutionProvider"])
    ent = s.get_inputs()[0].name
    meio, passo = SOBRA * HOP // 2, JANELA - SOBRA * HOP
    y = np.concatenate([np.zeros(meio, np.float32), x.astype(np.float32)])
    blocos = [np.pad(y[i:i + JANELA], (0, max(0, JANELA - len(y[i:i + JANELA])))) for i in range(0, len(y), passo)]
    partes = [s.run(["StatefulPartitionedCall:1", "StatefulPartitionedCall:2", "StatefulPartitionedCall:0"],
                    {ent: b[None, :, None]}) for b in blocos]
    n = int(len(x) / SR * FPS) + 1
    c = SOBRA // 2
    # cada bloco dá 172 quadros, mas a janela tem 171,25: posiciona cada um pelo tempo real
    saida = []
    for k in range(3):
        m = np.concatenate([p[k][0] for p in partes])
        tempos = np.concatenate([np.arange(172) / FPS + i * passo / SR - meio / SR for i in range(len(blocos))])
        ok = np.concatenate([(np.arange(172) >= c) & (np.arange(172) < 172 - c)] * len(blocos))
        idx = np.clip(np.searchsorted(tempos[ok], np.arange(n) / FPS), 0, ok.sum() - 1)
        saida.append(m[ok][idx])
    return saida


def ouvir_reforcado(x, modelo):
    """Ouve o som como está e com a parte harmônica realçada, e fica com o que cada um ouviu melhor.

    Gravações modernas, com vozes dobradas e efeitos, deixam o modelo tímido. O ganho traz essas
    gravações de volta ao nível em que a votação foi calibrada; nas outras ele fica em 1.
    """
    import librosa
    n, o, c = ouvir(x, modelo)
    n2, o2, _ = ouvir(librosa.effects.harmonic(x, margin=1.5), modelo)
    n = np.maximum(n, n2)
    pico = n.max(1)
    pico = pico[pico > .2]
    ganho = float(np.clip(.70 / np.median(pico), 1, 1.45)) if len(pico) else 1.0
    return np.minimum(1, n * ganho), np.maximum(o, o2), c, ganho
