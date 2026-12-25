"""Partitura em PDF, desenhada pelo próprio MuseScore."""
import subprocess
from pathlib import Path
from .partitura import achar_musescore, ambiente_musescore


def gerar(partitura, musescore=""):
    """Cria o PDF ao lado da partitura. Devolve o caminho, ou None (com aviso) se não der."""
    partitura = Path(partitura)
    saida = partitura.with_suffix(".pdf")
    cmd = achar_musescore(musescore)
    if not cmd:
        print("  Sem PDF: não encontrei o MuseScore. Informe o caminho em config.toml.", flush=True)
        return None
    antes = saida.stat().st_mtime_ns if saida.exists() else 0
    try:
        r = subprocess.run([*cmd, "-o", str(saida.resolve()), str(partitura.resolve())], capture_output=True, text=True, env=ambiente_musescore(), timeout=180)
        erro = r.stderr[-300:]
    except (OSError, subprocess.TimeoutExpired) as e:
        erro = str(e)[:300]
    if saida.exists() and saida.stat().st_mtime_ns != antes:
        return saida
    print(f"  Sem PDF: o MuseScore não conseguiu gerar. No MuseScore, use Arquivo > Exportar > PDF. {erro}", flush=True)
    return None
