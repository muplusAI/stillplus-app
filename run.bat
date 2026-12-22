@echo off
chcp 65001 > nul
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  call tools_find_python.bat || exit /b 1
  echo [Still+] 가상환경을 만들고 패키지를 설치합니다... 1~2분 걸립니다.
  call %%PY%% -m venv .venv || goto fail
  .venv\Scripts\python -m pip install --upgrade pip
)
.venv\Scripts\python -m pip install -q -r requirements.txt || goto fail
.venv\Scripts\python -m seoulstill %*
if errorlevel 1 (
  echo [실패] 실행 중 오류가 났습니다. 위 메시지나 stillplus.log 를 확인하세요.
  pause
  exit /b 1
)
exit /b 0
:fail
echo [실패] 설치 중 오류가 났습니다. 위 메시지를 확인하세요.
pause
exit /b 1
