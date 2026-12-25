"""Pulso e compasso, no ambiente "muscriptor" (Beat This!). Uso: batidas.py AUDIO SAIDA.json"""
import json, sys
import soundfile as sf
from beat_this.inference import Audio2Beats

x, sr = sf.read(sys.argv[1], dtype="float32", always_2d=True)
b, d = Audio2Beats(checkpoint_path="final0", device="cpu", dbn=False)(x.mean(1), sr)
json.dump({"batidas": [float(t) for t in b], "fortes": [float(t) for t in d]}, open(sys.argv[2], "w"))
