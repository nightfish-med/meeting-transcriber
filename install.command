#!/bin/zsh
set -eu
cd "$(dirname "$0")"
echo "建立這個專案專用的 Python 環境，不修改其他專案。"
if command -v python3.12 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3.12)"
elif command -v python3.11 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3.11)"
else
  echo "請先安裝 Python 3.12 與 ffmpeg：brew install python@3.12 ffmpeg"
  echo "Homebrew 安裝說明：https://brew.sh/"
  read "?按 Enter 結束。"
  exit 1
fi
if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "請先執行：brew install ffmpeg"
  read "?按 Enter 結束。"
  exit 1
fi
"$PYTHON_BIN" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
chmod +x start.command
echo "安裝完成。之後雙擊 start.command。首次轉錄時才下載模型。"
echo "本版未做功能或 Mac 實機驗證。"
read "?按 Enter 結束。"
