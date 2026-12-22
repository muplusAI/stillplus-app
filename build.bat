@echo off
chcp 65001 > nul
cd /d "%~dp0"
echo [Still+] Windows 실행 파일을 만듭니다. (무료판: 1~4단계)

if not exist .venv\Scripts\python.exe (
  call tools_find_python.bat || exit /b 1
  call %%PY%% -m venv .venv
  if errorlevel 1 (
    echo [실패] 가상환경을 만들지 못했습니다.
    if not defined CI pause
    exit /b 1
  )
)
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt pyinstaller

if not exist vendor\exiftool.exe (
  echo.
  echo [경고] vendor\exiftool.exe 가 없습니다. EXIF 기능 없이 빌드됩니다.
  echo        vendor\README.md 를 보고 넣은 뒤 다시 빌드하세요.
  echo.
)

rem 예전 빌드가 실행 중이면(또는 그 ExifTool 이 남아 있으면) dist 폴더를 지우지 못하므로 먼저 끈다
powershell -NoProfile -Command "Get-Process | Where-Object { $_.Path -like '%CD%\dist\StillPlus\*' } | Stop-Process -Force" 2>nul

set ICON=
if exist assets\icon.ico set ICON=--icon assets\icon.ico

rem 화면은 Windows 내장 WebView2 가 그린다 (Qt 없음).
rem 무료판: Pro 업로드 부품(requests · keyring)과 서비스 키 파일(assets\*_app.json)은 넣지 않는다.
rem Pro 를 켤 때는 아래 exclude 를 빼고 키 파일을 --add-data 로 넣는다 (문서 12).
.venv\Scripts\pyinstaller --noconfirm --clean --windowed --name StillPlus %ICON% ^
  --add-data "vendor;vendor" --add-data "assets\locales;assets\locales" ^
  --add-data "assets\icon.ico;assets" --add-data "assets\icon.png;assets" ^
  --add-data "seoulstill\web\static;seoulstill\web\static" ^
  --hidden-import clr --hidden-import webview.platforms.winforms --hidden-import webview.platforms.edgechromium ^
  --exclude-module PySide6 --exclude-module shiboken6 --exclude-module PyQt5 --exclude-module PyQt6 --exclude-module qtpy ^
  --exclude-module webview.platforms.qt --exclude-module webview.platforms.gtk --exclude-module webview.platforms.cef ^
  --exclude-module webview.platforms.cocoa --exclude-module webview.platforms.android --exclude-module gi ^
  --exclude-module requests --exclude-module keyring --exclude-module urllib3 --exclude-module certifi ^
  --exclude-module charset_normalizer --exclude-module idna ^
  --exclude-module seoulstill.pro ^
  --exclude-module numpy --exclude-module tkinter --exclude-module PIL._avif --exclude-module PIL.AvifImagePlugin ^
  launcher.py
if errorlevel 1 (
  echo [실패] 빌드 중 오류가 났습니다. 위 메시지를 확인하세요.
  if not defined CI pause
  exit /b 1
)

rem 인터넷에서 받은 zip 을 풀면 DLL 에 "인터넷에서 받음" 표시가 붙어 .NET 이 거부한다 -> 불러오도록 설정 파일을 함께 넣는다
copy /y packaging\windows\StillPlus.exe.config "dist\StillPlus\StillPlus.exe.config" >nul

rem ---------------------------------------------------------------- 용량 줄이기
rem ExifTool 폴더에 이미 있는 Perl DLL이 _internal 에 한 벌 더 들어간 것을 뺀다 (점검이 통과할 때만 지움).
set "R=dist\StillPlus\_internal"
set ROOTSLIM=perl532.dll libstdc++-6.dll libgcc_s_seh-1.dll libwinpthread-1.dll
for %%f in (%ROOTSLIM%) do if exist "%R%\%%f" ren "%R%\%%f" "%%~nxf.off"
echo [점검] 앱이 정상 실행되는지 확인합니다...
start "" /wait "dist\StillPlus\StillPlus.exe" --selftest
if errorlevel 1 (
  echo [안내] 점검 실패 - 뺐던 부품을 되돌립니다.
  for %%f in (%ROOTSLIM%) do if exist "%R%\%%f.off" ren "%R%\%%f.off" "%%~nxf"
  rem GitHub Actions(CI)에서는 점검 실패를 빌드 실패로
  if defined CI ( echo [실패] 자가 점검 실패 - 3 이미지 형식 / 4 모듈 / 5 ExifTool / 6 화면 서버 / 7 https 인증서 / 8 Windows 창 부품 & exit /b 1 )
) else (
  echo [점검] 통과
  for %%f in (%ROOTSLIM%) do if exist "%R%\%%f.off" del /q "%R%\%%f.off"
)

rem ---------------------------------------------------------------- 라이선스 · 이용약관
.venv\Scripts\python tools\collect_licenses.py dist\StillPlus build\StillPlus
copy /y EULA.md "dist\StillPlus\EULA.txt" >nul

rem ---------------------------------------------------------------- 배포용 zip
for /f %%v in ('.venv\Scripts\python -c "import seoulstill;print(seoulstill.__version__)"') do set VER=%%v
if exist "dist\StillPlus-%VER%-win-x64.zip" del /q "dist\StillPlus-%VER%-win-x64.zip"
powershell -NoProfile -Command "Compress-Archive -Path 'dist\StillPlus' -DestinationPath 'dist\StillPlus-%VER%-win-x64.zip' -CompressionLevel Optimal"
for %%z in ("dist\StillPlus-%VER%-win-x64.zip") do set /a ZIPMB=%%~zz/1048576
for /f %%s in ('powershell -NoProfile -Command "[math]::Round((Get-ChildItem -Recurse 'dist\StillPlus' | Measure-Object Length -Sum).Sum/1MB)"') do set DIRMB=%%s

if exist build rmdir /s /q build
echo.
echo [완료] dist\StillPlus\StillPlus.exe   (폴더 약 %DIRMB%MB)
echo        배포용 압축 파일: dist\StillPlus-%VER%-win-x64.zip  (약 %ZIPMB%MB)
echo        받는 사람은 압축을 푼 뒤 StillPlus.exe 를 실행하면 됩니다. (Windows 10/11, WebView2 사용)
if not defined CI explorer dist\StillPlus
if not defined CI pause
