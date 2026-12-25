"""Ouvido 2, no ambiente "muscriptor". Uso: muscriptor_notas.py MODELO SAIDA.json AUDIO..."""
import json, sys
import torch
from muscriptor import NoteEndEvent, NoteStartEvent, TranscriptionModel

ORDEM = ["large", "medium", "small"]


def carregar(modelo):
    gpu = torch.cuda.is_available()
    pequena = gpu and torch.cuda.get_device_properties(0).total_memory < 9e9
    # em placas de até 8 GB, metade da precisão numérica para caber na memória
    return TranscriptionModel.load_model(modelo, dtype="float16" if pequena else None)


def ouvir(m, arq):
    abertas, notas = {}, []
    for e in m.transcribe(arq, instruments=["voice"]):
        if isinstance(e, NoteStartEvent):
            abertas[e.index] = e
        elif isinstance(e, NoteEndEvent):
            i = e.start_event
            abertas.pop(i.index, None)
            notas.append([float(i.start_time), float(e.end_time), int(i.pitch)])
    return notas


def main():
    modelo, saida, audios = sys.argv[1], sys.argv[2], sys.argv[3:]
    if modelo == "auto":
        modelo = "large" if torch.cuda.is_available() else "small"
    fila = ORDEM[ORDEM.index(modelo):] if modelo in ORDEM else [modelo]
    for i, nome in enumerate(fila):
        try:
            print(f"  MuScriptor ({nome})...", flush=True)
            m = carregar(nome)
            r = [ouvir(m, a) for a in audios]
            json.dump({"modelo": nome, "notas": r}, open(saida, "w"))
            return
        except torch.cuda.OutOfMemoryError:
            m = None
            torch.cuda.empty_cache()
            if i + 1 == len(fila):
                raise
            print(f"  o modelo {nome} não coube na placa de vídeo; tento o {fila[i + 1]}", flush=True)


try:
    main()
except Exception as e:
    if type(e).__name__ == "ModelDownloadError":
        sys.exit("O MuScriptor precisa de uma conta gratuita no Hugging Face (veja INSTALAR.md, passo 2).")
    raise
