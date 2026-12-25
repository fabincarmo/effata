"""Ler, cortar e gravar áudio."""
import shutil, subprocess
from pathlib import Path
import numpy as np
import soundfile as sf

EXTENSOES = (".wav", ".flac", ".mp3", ".m4a", ".ogg", ".opus", ".aac", ".wma", ".mp4", ".mkv", ".webm")


def ffmpeg():
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def cortar(origem, destino, de=0.0, ate=None, sr=44100):
    """Grava em WAV estéreo o pedaço pedido do arquivo original."""
    fim = [] if ate is None else ["-t", f"{ate - de:.4f}"]
    r = subprocess.run([ffmpeg(), "-v", "error", "-y", "-ss", f"{de:.4f}", "-i", str(origem), *fim, "-vn",
                        "-ac", "2", "-ar", str(sr), "-c:a", "pcm_f32le", str(destino)], capture_output=True, text=True)
    if r.returncode or not Path(destino).exists():
        raise SystemExit(f"Não consegui ler o áudio {Path(origem).name}:\n{r.stderr[-500:]}")
    if sf.info(str(destino)).frames < sr // 2:
        raise SystemExit("O trecho pedido fica fora da música. Confira --de e --ate.")


def ler(arq, sr=None, mono=False):
    x, taxa = sf.read(str(arq), dtype="float32", always_2d=True)
    if mono:
        x = x.mean(1, keepdims=True)
    if sr and sr != taxa:
        import librosa
        x = librosa.resample(x.T, orig_sr=taxa, target_sr=sr, res_type="soxr_hq").T
        taxa = sr
    return (x[:, 0] if mono else x), taxa


def gravar_mp3(arq, x, sr, velocidade=1.0):
    """Grava MP3; velocidade < 1 deixa mais lento sem mudar a altura."""
    filtro = ["-af", f"atempo={velocidade}"] if velocidade != 1 else []
    x = np.asarray(x, np.float32)
    canais = 1 if x.ndim == 1 else x.shape[1]
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", str(canais), "-i", "-",
                    *filtro, "-b:a", "192k", str(arq)], input=x.tobytes(), check=True)
