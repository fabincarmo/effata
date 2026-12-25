"""Baixa os modelos de um ambiente. Uso: baixar.py separar|muscriptor|vespa"""
import logging, os, sys
from pathlib import Path


def config(parte):
    try:
        import tomllib
        return tomllib.loads((Path(__file__).resolve().parent.parent / "config.toml").read_text(encoding="utf-8"))[parte]
    except Exception:
        return {}


def separar():
    from audio_separator.separator import Separator
    c = config("separar")
    pasta = os.environ.get("EFFATA_MODELOS_SEPARAR") or str(Path.home() / ".cache/effata/separar")
    Path(pasta).mkdir(parents=True, exist_ok=True)
    s = Separator(log_level=logging.WARNING, model_file_dir=pasta)
    for m in (c.get("modelo_vocal", "vocals_mel_band_roformer.ckpt"),
              c.get("modelo_reverberacao", "dereverb_mel_band_roformer_anvuew_sdr_19.1729.ckpt"),
              c.get("modelo_principal", "mel_band_roformer_karaoke_aufr33_viperx_sdr_10.1956.ckpt")):
        print("  " + m, flush=True)
        s.download_model_files(m)


def muscriptor():
    import torch
    from muscriptor.transcription_model import _resolve_source
    from muscriptor.utils.download import download_if_necessary
    from beat_this.inference import load_checkpoint
    print("  detector de pulso", flush=True)
    try:
        load_checkpoint("final0")
    except Exception:
        print("  o detector de pulso não baixou; sem ele, o compasso sai só pelas vozes", flush=True)
    if not config("ouvidos").get("muscriptor", True):
        print("  MuScriptor desligado em config.toml; não baixo o modelo", flush=True)
        return
    for t in (("large", "medium") if torch.cuda.is_available() else ("small",)):
        print(f"  MuScriptor {t}", flush=True)
        download_if_necessary(_resolve_source(t))


def vespa():
    from m0tet import M0TET
    from vespa import VESPA
    if not config("ouvidos").get("vespa", True):
        print("  VESPA desligado em config.toml; não baixo o modelo", flush=True)
        return
    print("  M0TET e VESPA", flush=True)
    M0TET.from_pretrained(device="cpu")
    VESPA.from_pretrained(device="cpu")


try:
    {"separar": separar, "muscriptor": muscriptor, "vespa": vespa}[sys.argv[1]]()
except Exception as e:
    if type(e).__name__ == "ModelDownloadError":
        sys.exit("  O MuScriptor pede uma conta gratuita no Hugging Face. Faça o passo 2 de INSTALAR.md.")
    sys.exit(f"  Não consegui baixar: {type(e).__name__}: {str(e)[:300]}")
