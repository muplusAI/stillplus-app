@echo off
rem Still+: Python 3 찾기. 찾으면 PY 변수에 실행 명령을 넣고 0, 없으면 1을 돌려줌.
set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if defined PY exit /b 0
python --version >nul 2>&1 && set "PY=python"
if defined PY exit /b 0
if exist "%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" set "PY="%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" -3"
if defined PY exit /b 0

echo.
echo [안내] 이 PC에 Python이 설치되어 있지 않습니다.
where winget >nul 2>&1
if errorlevel 1 goto manual
choice /C YN /M "지금 Python 3.12를 자동으로 설치할까요 (winget)"
if errorlevel 2 goto manual
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
echo.
echo [안내] 설치가 끝났습니다. 이 창을 닫고 같은 파일을 다시 더블클릭하세요.
pause
exit /b 1

:manual
echo.
echo  1) https://www.python.org/downloads/ 에서 Python 3.12 설치 파일을 받습니다.
echo  2) 설치 첫 화면에서 "Add python.exe to PATH" 를 꼭 체크하고 Install Now.
echo  3) 설치 후 이 파일을 다시 더블클릭하세요.
start "" https://www.python.org/downloads/
pause
exit /b 1
