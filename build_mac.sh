#!/bin/bash
# Still+ Mac 앱 만들기 (Apple Silicon · 무료판 1~4단계)
#   Mac 에서:            ./build_mac.sh
#   GitHub Actions 에서: .github/workflows/build-mac.yml 이 이 파일을 실행
# 결과: dist/StillPlus.app, dist/StillPlus-<버전>-mac.dmg
# 서명: 지금은 ad-hoc 서명만 (Apple 개발자 계정 없음) → 받은 사람은 처음 한 번 '그래도 열기' 필요 (README)
set -euo pipefail
cd "$(dirname "$0")"
echo "[Still+] Mac 앱을 만듭니다. (무료판: 1~4단계, Apple Silicon)"

PY="${PYTHON:-python3}"
if [ ! -x .venv/bin/python ]; then
  "$PY" -m venv .venv
fi
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt pyinstaller

# ---------------------------------------------------------------- ExifTool (펄 배포판, macOS 기본 perl 로 실행)
if [ ! -f vendor/exiftool/exiftool ]; then
  echo "[ExifTool] vendor/exiftool 이 없어 exiftool.org 에서 받습니다..."
  ETV="$(curl -fsSL https://exiftool.org/ver.txt | tr -d '[:space:]')"
  # 배포 파일은 SourceForge 에 있음 (exiftool.org 는 버전 번호만) — 안 되면 exiftool.org 직접 주소도 시도
  curl -fsSL "https://sourceforge.net/projects/exiftool/files/Image-ExifTool-${ETV}.tar.gz/download" -o /tmp/exiftool.tgz \
    || curl -fsSL "https://exiftool.org/Image-ExifTool-${ETV}.tar.gz" -o /tmp/exiftool.tgz
  tar -tzf /tmp/exiftool.tgz >/dev/null   # 받은 것이 진짜 압축 파일인지 (안내 페이지가 오면 여기서 멈춤)
  rm -rf vendor/exiftool && mkdir -p vendor/exiftool
  tar -xzf /tmp/exiftool.tgz -C vendor/exiftool --strip-components 1
  echo "[ExifTool] ${ETV}"
fi
# 앱에는 실행에 필요한 것만 (exiftool 스크립트 + lib + 라이선스 문구가 든 README)
rm -rf build/exiftool_min && mkdir -p build/exiftool_min
cp vendor/exiftool/exiftool build/exiftool_min/
cp -R vendor/exiftool/lib build/exiftool_min/
[ -f vendor/exiftool/README ] && cp vendor/exiftool/README build/exiftool_min/README_LICENSE

# ---------------------------------------------------------------- PyInstaller
rm -rf build/StillPlus dist/StillPlus dist/StillPlus.app
.venv/bin/pyinstaller --noconfirm --clean --windowed --name StillPlus \
  --icon assets/icon.icns --osx-bundle-identifier com.muplus.stillplus --target-architecture arm64 \
  --add-data "assets/locales:assets/locales" --add-data "assets/icon.png:assets" \
  --add-data "seoulstill/web/static:seoulstill/web/static" \
  --add-data "build/exiftool_min:vendor/exiftool" \
  --hidden-import webview.platforms.cocoa \
  --exclude-module PySide6 --exclude-module shiboken6 --exclude-module PyQt5 --exclude-module PyQt6 --exclude-module qtpy \
  --exclude-module webview.platforms.qt --exclude-module webview.platforms.gtk --exclude-module webview.platforms.cef \
  --exclude-module webview.platforms.winforms --exclude-module webview.platforms.edgechromium \
  --exclude-module webview.platforms.mshtml --exclude-module webview.platforms.android --exclude-module clr --exclude-module gi \
  --exclude-module requests --exclude-module keyring --exclude-module urllib3 \
  --exclude-module charset_normalizer --exclude-module idna \
  --exclude-module seoulstill.pro \
  --exclude-module numpy --exclude-module tkinter --exclude-module PIL._avif --exclude-module PIL.AvifImagePlugin \
  launcher.py

APP=dist/StillPlus.app
VER="$(.venv/bin/python -c 'import seoulstill;print(seoulstill.__version__)')"
PL="$APP/Contents/Info.plist"
plset() { /usr/libexec/PlistBuddy -c "Set :$1 $2" "$PL" 2>/dev/null || /usr/libexec/PlistBuddy -c "Add :$1 $3 $2" "$PL"; }
plset CFBundleDisplayName "Still+" string
plset CFBundleName "Still+" string
plset CFBundleShortVersionString "$VER" string
plset CFBundleVersion "$VER" string
plset NSHumanReadableCopyright "© 2026 Muplus Corp." string
plset LSMinimumSystemVersion "12.0" string
plset NSHighResolutionCapable true bool

# ---------------------------------------------------------------- 라이선스 · 이용약관 (Contents/Resources)
.venv/bin/python tools/collect_licenses.py "$APP" build/StillPlus
cp EULA.md "$APP/Contents/Resources/EULA.txt"

# Info.plist · 파일을 바꿨으니 다시 서명 (Apple Silicon 은 서명 없는 앱을 아예 못 띄움 — ad-hoc 서명)
codesign --force --deep --sign - "$APP"

# ---------------------------------------------------------------- 자가 점검
echo "[점검] 앱이 정상 실행되는지 확인합니다..."
if "$APP/Contents/MacOS/StillPlus" --selftest; then
  echo "[점검] 통과"
else
  code=$?
  echo "[실패] 자가 점검 코드 $code (3 이미지 형식 · 4 모듈 · 5 ExifTool · 6 화면 서버 · 7 https 인증서)"
  exit 1
fi

# ---------------------------------------------------------------- 배포용 dmg (앱 + 응용 프로그램 바로 가기)
DMG="dist/StillPlus-${VER}-mac-arm64.dmg"
rm -rf build/dmg "$DMG" && mkdir -p build/dmg
cp -R "$APP" build/dmg/
ln -s /Applications build/dmg/Applications
hdiutil create -volname "Still+ ${VER}" -srcfolder build/dmg -ov -format UDZO "$DMG" >/dev/null
echo
echo "[완료] $APP"
echo "       배포용: $DMG  (약 $(du -m "$DMG" | cut -f1)MB)"
