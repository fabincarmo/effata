#!/usr/bin/env bash
# Effatá. Uso: bash effata.sh [painel|tirar|conferir|revisar] [música] [opções]
AQUI="$(cd "$(dirname "$0")" && pwd)"
AMB="${EFFATA_AMBIENTES:-$HOME/.local/share/effata}/base/bin/python"
[ -x "$AMB" ] || { echo "Falta instalar. Rode: bash \"$AQUI/instalar.sh\""; exit 1; }
PYTHONPATH="$AQUI${PYTHONPATH:+:$PYTHONPATH}" exec "$AMB" -P -W ignore -m motor "$@"
