"""Ouvido 3, no ambiente "vespa". Uso: vespa_vozes.py SAIDA_PREFIXO AUDIO...

Para cada áudio grava PREFIXO{i}.npz com a altura de cada cantor segundo dois modelos (M0TET e VESPA)
e, para o primeiro, o som de cada cantor separado.
"""
import sys
import numpy as np
import soundfile as sf
import torch


def main():
    prefixo, audios = sys.argv[1], sys.argv[2:]
    from m0tet import M0TET
    from vespa import VESPA
    print("  VESPA...", flush=True)
    achados = [{} for _ in audios]
    xs = [sf.read(a, dtype="float32", always_2d=True) for a in audios]
    m = M0TET.from_pretrained()
    for d, (x, sr) in zip(achados, xs):
        r = m.transcribe(x, sr)
        d.update(f0_a=np.asarray(r["f0"]), t_a=np.asarray(r["times"]))
    del m
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    v = VESPA.from_pretrained()
    for i, (d, (x, sr)) in enumerate(zip(achados, xs)):
        r = v.separate(x, sr)
        d.update(f0_b=np.asarray(r["f0"]), t_b=np.asarray(r["times"]))
        if i == 0:
            for k, ativo in enumerate(r["active"]):
                if ativo:
                    sf.write(f"{prefixo}_cantor{k}.wav", r["sources"][k], sr)
    for i, d in enumerate(achados):
        np.savez(f"{prefixo}{i}.npz", **d)


main()
