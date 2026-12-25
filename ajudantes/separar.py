"""Roda no ambiente "separar". Tira o instrumental, a reverberação e separa a voz principal.

Uso: separar.py ENTRADA PASTA so_vocal(0/1) reverb(0/1) principal(0/1) MODELO_VOCAL MODELO_REVERB MODELO_PRINCIPAL
Grava vocal.wav, instrumental.wav, principal.wav e apoio.wav em PASTA.
"""
import logging, os, sys
from pathlib import Path
import numpy as np
import soundfile as sf

MODELOS = os.environ.get("EFFATA_MODELOS_SEPARAR") or str(Path.home() / ".cache/effata/separar")


def escolher(partes, nomes):
    """Acha uma saída pelo nome; a lista vem da mais específica para a mais geral."""
    norm = {k.lower().replace(" ", "").replace("-", ""): v for k, v in partes.items()}
    for n in nomes:
        if n in norm:
            return norm[n]
    return None


def rms(x):
    return float(np.sqrt(np.mean(np.square(x))) + 1e-12)


def main():
    ent, pasta, so_vocal, tirar_reverb, principal, m_voc, m_rev, m_pri = sys.argv[1:9]
    pasta = Path(pasta)
    import torch
    from audio_separator.separator import Separator
    Path(MODELOS).mkdir(parents=True, exist_ok=True)
    x, sr = sf.read(ent, dtype="float32", always_2d=True)
    if x.shape[1] == 1:
        x = np.repeat(x, 2, 1)

    def rodar(modelo, audio):
        # um modelo por vez na memória da placa
        s = Separator(log_level=logging.ERROR, model_file_dir=MODELOS, output_dir=str(pasta), sample_rate=sr,
                      normalization_threshold=1.0, use_autocast=torch.cuda.is_available())
        s.load_model(modelo)
        r = s.separate_numpy(audio, sr)
        del s
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        return {k: np.asarray(v, np.float32)[:len(audio)] for k, v in r.items()}

    vocal = x
    if so_vocal != "1":
        print("  tirando o instrumental...", flush=True)
        p = rodar(m_voc, x)
        vocal = escolher(p, ["vocals", "vocal"])
        if vocal is None:
            sys.exit(f"O modelo {m_voc} não devolveu a parte vocal (veio: {', '.join(p)}).")
        resto = x[:len(vocal)] - vocal
        # nível de cada segundo: um barulho solto não conta como banda
        seg = [rms(resto[i:i + sr]) for i in range(0, max(1, len(resto) - sr // 2), sr)]
        if np.percentile(seg, 75) > .1 * rms(vocal):
            sf.write(pasta / "instrumental.wav", resto, sr, subtype="FLOAT")
        else:
            print("  este áudio já é praticamente só de vozes (sem banda para ajudar no compasso e nos acordes)", flush=True)
        if rms(vocal) < 10 ** (-50 / 20):
            sys.exit("Quase não há voz neste trecho. Confira --de e --ate.")
    sf.write(pasta / "vocal_cheio.wav", vocal, sr, subtype="FLOAT")
    if tirar_reverb == "1":
        print("  reduzindo a reverberação...", flush=True)
        try:
            seco = escolher(rodar(m_rev, vocal), ["noreverb", "dry"])
            if seco is not None and rms(seco) > .15 * rms(vocal):
                vocal = seco
        except Exception as e:
            print(f"  não deu para reduzir a reverberação ({type(e).__name__}); sigo sem isso", flush=True)
    sf.write(pasta / "vocal.wav", vocal, sr, subtype="FLOAT")
    if principal == "1":
        print("  separando a voz principal das de apoio...", flush=True)
        try:
            v = escolher(rodar(m_pri, vocal), ["vocals", "vocal", "karaoke", "lead"])
            if v is None:
                print("  o modelo não devolveu a voz principal; sigo sem isso", flush=True)
            elif rms(v) < .08 * rms(vocal) or rms(vocal[:len(v)] - v) < .08 * rms(vocal):
                print("  não há solista destacado do grupo; ouço todas as vozes juntas", flush=True)
            else:
                sf.write(pasta / "principal.wav", v, sr, subtype="FLOAT")
                sf.write(pasta / "apoio.wav", vocal[:len(v)] - v, sr, subtype="FLOAT")
        except Exception as e:
            print(f"  não deu para separar a voz principal ({type(e).__name__}); sigo sem isso", flush=True)


main()
