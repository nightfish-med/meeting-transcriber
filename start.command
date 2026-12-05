#!/bin/zsh
set -eu
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then
  echo "請先執行 install.command。"
  read "?按 Enter 結束。"
  exit 1
fi
export PYTORCH_ENABLE_MPS_FALLBACK=1
export TOKENIZERS_PARALLELISM=false
exec .venv/bin/python app.py
