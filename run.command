#!/bin/bash
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "[Still+] 가상환경을 만들고 패키지를 설치합니다..."
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt
fi
.venv/bin/python -m seoulstill "$@"
