"""Situação de cada música."""
import json
from . import audio


def mostrar(musicas, saida):
    print("\nEffatá\n")
    feitos = sorted(p for p in saida.glob("*") if (p / "partitura.musicxml").exists()) if saida.exists() else []
    usados = set()
    for p in feitos:
        try:
            usados.add(json.loads((p / "ajustes.json").read_text())["musica"])
        except Exception:
            pass
        passo = ("pronto; leve para o coral-estudio" if (p / "revisada.musicxml").exists() else
                 "rode: bash effata.sh conferir " + p.name if any(p.glob("corrigida.*")) or any(p.glob("*.mscz")) else
                 "abra a partitura no MuseScore e confira as notas coloridas")
        print(f"  {p.name:28} partitura feita. Próximo passo: {passo}")
    arqs = sorted(a for a in musicas.glob("*") if a.suffix.lower() in audio.EXTENSOES)
    for a in arqs:
        if a.stem not in usados:
            print(f"  {a.stem:28} rode: bash effata.sh tirar \"{a.stem}\" --de 0:00 --ate 0:30")
    if not arqs and not feitos:
        print("  Nenhuma música ainda. Coloque o áudio na pasta musicas/")
    print("\nPasso a passo em FLUXO.md\n")
