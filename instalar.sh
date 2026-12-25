#!/usr/bin/env bash
# Instala o Effatá em ambientes separados do resto do computador. Pode rodar de novo à vontade.
# Uso: bash instalar.sh            instala e baixa os modelos
#      bash instalar.sh --modelos  só baixa os modelos que faltam
set -e
AQUI="$(cd "$(dirname "$0")" && pwd)"
LUGAR="$HOME/.local/share/effata"
CACHE="$HOME/.cache/effata"
# quem instalou quando o projeto se chamava coral-ouvido aproveita tudo o que já baixou
for d in "$HOME/.local/share" "$HOME/.cache"; do
  if [ -d "$d/coral-ouvido" ] && [ ! -e "$d/effata" ]; then ln -s coral-ouvido "$d/effata"; fi
done
mkdir -p "$LUGAR" "$CACHE"
export PATH="$HOME/.local/bin:$PATH"
FALTOU=""

if [ "$1" != "--modelos" ]; then
  LIVRE=$(df -Pk "$HOME" | awk 'NR==2 {print int($4/1048576)}')
  [ "$LIVRE" -ge 25 ] || echo "Aviso: há $LIVRE GB livres; o recomendado é 25 GB."
  command -v uv >/dev/null || { echo "Baixando o instalador uv..."; curl -LsSf https://astral.sh/uv/install.sh | sh; }
  command -v git >/dev/null || { echo "Falta o git. No Ubuntu/Mint/Debian: sudo apt install git"; exit 1; }
  criar() { [ -x "$LUGAR/$1/bin/python" ] || uv venv -q --python 3.12 "$LUGAR/$1"; }
  por() { uv pip install --python "$LUGAR/$1/bin/python" "${@:2}"; }
  # versão do PyTorch certa para o seu driver da NVIDIA; se esse servidor falhar, usa a versão comum
  por_gpu() { por "$1" --torch-backend=auto "${@:2}" || { echo "  tentando a versão comum do PyTorch..."; por "$1" "${@:2}"; }; }

  echo; echo "1 de 4: programa principal"
  criar base
  por base numpy scipy soundfile librosa soxr onnxruntime imageio-ffmpeg "setuptools<81"
  echo; echo "2 de 4: separação do vocal (a parte pesada: vários GB)"
  criar separar
  # o diffq exigiria compilador e só serve para modelos que não usamos
  echo "diffq; python_version < '3'" > "$LUGAR/sem-diffq.txt"
  por_gpu separar --override "$LUGAR/sem-diffq.txt" "audio-separator[cpu]==0.49.2" || FALTOU="$FALTOU separação"
  SP="$("$LUGAR/separar/bin/python" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
  [ -e "$SP/diffq" ] || echo "class DiffQuantizer: pass
class UniformQuantizer: pass
def restore_quantized_state(*a, **k): raise RuntimeError('diffq não instalado')" > "$SP/diffq.py"
  echo; echo "3 de 4: MuScriptor"
  criar muscriptor
  por_gpu muscriptor "muscriptor==0.4.0" || FALTOU="$FALTOU MuScriptor"
  echo; echo "4 de 4: VESPA"
  criar vespa
  por_gpu vespa "git+https://github.com/Junst/VESPA.git" || FALTOU="$FALTOU VESPA"
fi

echo; echo "Baixando os modelos..."
if [ ! -s "$CACHE/basic-pitch.onnx" ]; then
  T="$(mktemp -d)"
  uv pip install -q --no-deps --target "$T" --python "$LUGAR/base/bin/python" "basic-pitch==0.4.0"
  cp "$T/basic_pitch/saved_models/icassp_2022/nmp.onnx" "$CACHE/basic-pitch.onnx"
  rm -rf "$T"
fi
"$LUGAR/separar/bin/python" -W ignore "$AQUI/ajudantes/baixar.py" separar || FALTOU="$FALTOU modelos-da-separação"
"$LUGAR/muscriptor/bin/python" -W ignore "$AQUI/ajudantes/baixar.py" muscriptor || FALTOU="$FALTOU modelo-do-MuScriptor"
"$LUGAR/vespa/bin/python" -W ignore "$AQUI/ajudantes/baixar.py" vespa || FALTOU="$FALTOU modelo-do-VESPA"

echo
"$LUGAR/separar/bin/python" -W ignore -c "
import torch
print('Placa de vídeo em uso:', torch.cuda.get_device_name(0)) if torch.cuda.is_available() else print('ATENÇÃO: a placa de vídeo não foi reconhecida; vai funcionar, mas bem devagar. Veja INSTALAR.md.')" || true
if [ -n "$FALTOU" ]; then
  echo "Faltou:$FALTOU. Veja INSTALAR.md e rode de novo: bash instalar.sh --modelos"
  exit 1
fi
echo "Tudo pronto. Coloque uma música em musicas/ e veja FLUXO.md"
