# Still+ (StillPlus)

> 0.4.0 에서 이름이 SeoulStill → **Still+** 로 바뀌었어요. 예전 이름으로 남은 설정 폴더 · 보정 파일 · 환경 변수는 그대로 읽어요 (아래 '예전 이름에서 옮겨 오기').

필름 스캔 사진을 위한 간단한 데스크톱 사진 관리 앱 (Windows / Mac).
화면은 HTML/CSS/JS(pywebview, Windows 는 내장 WebView2), 기능은 Python — EXIF는 ExifTool, 보정·리사이즈는 Pillow.

**무료: 1 불러오기 · EXIF → 2 파일명 · 폴더 → 3 보정 → 4 내보내기.**
**Pro: 네거 변환 · 5 업로드(네이버 카페 · Google Drive · Dropbox) · 촬영 메모 맞추기 · 동기화 · 계정/구독.**
지금 빌드는 무료판이라 Pro 기능은 꺼져 있어요 (`seoulstill/edition.py` 의 `PRO_ENABLED`, 개발 중에는 환경 변수 `STILLPLUS_PRO=1` 로 잠깐 켜 볼 수 있음).
Pro 코드는 `seoulstill/pro/` 한 폴더에 있고, **공개 저장소에는 없어요** — 그 폴더가 없으면 앱은 무료판으로 동작합니다 (`edition.PRO_AVAILABLE`).
돈을 내야 쓰게 잠그는 것은 `seoulstill/pro/license.py` 의 `ENFORCE` — 판매 전이라 지금은 꺼져 있어 Pro 기능이 모두 열려 있습니다.
Pro 를 켤 때 업로드는 `assets/naver_app.json` · `assets/cloud_app.json` 키 파일이 있어야 동작합니다.

## 저장소 · 공개 범위

| 저장소 | 공개 | 들어 있는 것 |
|---|---|---|
| `muplusAI/stillplus-app` | 공개 (보기만 허용, [LICENSE.md](LICENSE.md)) | 무료판 소스 · Windows/Mac 빌드(GitHub Actions, 공개 저장소라 무료) |
| `muplusAI/stillplus-releases` | 공개 | 배포 파일(Releases) · `update.json`(Pages) |
| `muplusAI/stillplus` | 비공개 (보관만, 빌드 안 돌림) | 전체 소스 = 무료판 + `seoulstill/pro/` · `tests/pro/` |

공개 저장소에서 빼는 것은 [`.publicignore`](.publicignore) 에 적어요. Pro 판 빌드는 PC 에서 (Windows `build.bat`, 문서 12).

## 실행

1. **Python 3.10 이상** 설치 (Windows는 python.org 설치 시 "Add to PATH" 체크)
2. **ExifTool** 준비 — `vendor/README.md` 참고 (없어도 앱은 열리지만 EXIF 읽기/쓰기가 안 됨)
3. 실행
   - Windows: `run.bat` 더블클릭
   - Mac: `run.command` 더블클릭 (처음 한 번 `chmod +x run.command`)
   - 직접 실행: `python -m seoulstill [스캔 폴더 경로]` (`--browser` 로 브라우저에서 보기, `--debug` 로 개발자 도구)

처음 실행할 때 `.venv` 가상환경을 만들고 패키지를 설치합니다(1~2분).
실행 기록은 `stillplus.log` (소스 실행은 프로젝트 폴더, exe 는 exe 옆)에 남습니다.

## exe 실행 파일 만들기 (Windows)

1. `vendor\exiftool.exe`와 `vendor\exiftool_files\`를 넣어 둡니다 (exe 안에 함께 들어감)
2. `build.bat` 더블클릭 → 2~5분 후 `dist\StillPlus\StillPlus.exe` 생성 (자가 점검 · 라이선스 원문 · zip 까지)
3. 배포는 `dist\StillPlus` **폴더 전체** 또는 `dist\StillPlus-<버전>-win-x64.zip`

- 1.0 빌드에는 업로드 부품(requests · keyring)과 서비스 키 파일(`assets\*_app.json`)을 넣지 않습니다
- 아이콘: `assets\icon.ico` 가 exe · 창 · 작업 표시줄에 적용됨
- Mac `.app`은 Mac에서 빌드해야 합니다 (PyInstaller는 다른 OS용으로 빌드 불가) → 아래 'Mac 앱 만들기'
- 서명하지 않은 exe는 처음 실행 시 SmartScreen 경고가 뜰 수 있습니다 ("추가 정보 → 실행")

## 예전 이름에서 옮겨 오기 (0.4.0)

| 무엇 | 새 이름 | 예전 이름 (legacy) | 어떻게 |
|---|---|---|---|
| 사진 폴더의 보정 · 작업 기록 파일 | `.stillplus.json` | `.seoulstill.json` | 새 파일이 없으면 예전 파일을 읽고, 저장할 때 새 이름으로 쓴 뒤 예전 파일을 지움 (원본 사진은 그대로) |
| 설정 폴더 | `%APPDATA%\StillPlus` | `%APPDATA%\SeoulStill` | 처음 실행 때 새 폴더가 없으면 예전 폴더를 통째로 복사 (예전 폴더는 남겨 둠) |
| 환경 변수 | `STILLPLUS_*` | `SEOULSTILL_*` | 새 이름을 먼저 보고 없으면 예전 이름 |
| 키체인 | `StillPlus.*` | `SeoulStill.*` | 새 이름에 없으면 예전 이름에서 읽어 옮김 |
| 라이선스 키 앞자리 | `STPL-` | `SSTL-` | 둘 다 받음 |

파이썬 패키지 이름은 `seoulstill` 그대로예요 (사용자에게 보이지 않음). 남은 예전 이름 점검: `python tools/name_check.py`

## Mac 앱 만들기 (Apple Silicon)

Mac 이 없으면 **GitHub Actions** 의 Mac 서버에서 만듭니다.
1. 이 폴더를 GitHub 저장소(비공개)에 올립니다 (`assets/*_app.json` 키 파일은 `.gitignore` 로 빠짐)
2. 저장소 → **Actions → '빌드 (Windows · Mac)' → Run workflow** (또는 `v0.5.0` 처럼 `v` 로 시작하는 태그를 올리면 자동)
3. 10분쯤 뒤 실행 기록 아래 **Artifacts → StillPlus-mac** (Windows 는 StillPlus-win) 을 받으면 `StillPlus-<버전>-mac-arm64.dmg`

Mac 이 있으면 `./build_mac.sh` (ExifTool 펄 배포판을 exiftool.org 에서 받아 `vendor/exiftool/` 에 넣고, `dist/StillPlus.app` · dmg 를 만듦).

- Apple Silicon(M1 이상) · macOS 12 이상. Intel Mac 은 지원하지 않음
- **서명 없음(ad-hoc)** — 받은 사람은 처음 한 번: dmg 를 열어 앱을 '응용 프로그램'으로 끌어 놓고 실행 → 막히면 **시스템 설정 › 개인정보 보호 및 보안 › '그래도 열기'**. 판매할 때는 Apple 개발자 계정(연 $99)으로 서명 · 공증
- 설정 폴더 `~/Library/Application Support/StillPlus`, 실행 기록 `~/Library/Logs/StillPlus/stillplus.log`
- ExifTool 은 macOS 기본 `/usr/bin/perl` 로 실행 (앱 안 `Contents/Resources/vendor/exiftool`)
- 화면은 macOS 내장 WebKit(WKWebView). 단축키는 ⌘ (화면의 'Ctrl' 표시도 ⌘ 로 바뀜)

## 도움말

F1 또는 상단 바 ? 아이콘 → 창 하나(메모+ 도움말과 같은 짜임): 왼쪽 탭 시작하기 · 단계별 사용법 · 단축키 · 파일 · 백업 · 문제 해결 · 개인정보, 아래 줄 문의 메일 · [정보 복사].
내용은 `static/index.html` 의 `#helpDlg` (한국어 원문, 번역은 en.json), 동작은 `static/js/help.js`. 작업 화면에서 F1 → 지금 단계 설명, 그 밖에는 마지막에 본 탭. 기능을 바꾸면 도움말 문구도 같이 고칠 것.

## 업데이트 확인 · 새 버전 배포 (메모+ 와 같은 구조)

앱은 **알려 주기만** 하고 설치는 사용자가 해요 (서명이 생기면 자동 설치로 바꿀 수 있음).
- 앱: `seoulstill/core/updates.py` — 켜고 30초 뒤 + 24시간마다 `https://muplusai.github.io/stillplus-releases/update.json` 하나를 받아 버전 비교. 보내는 것은 그 GET 하나(User-Agent `StillPlus/버전`)뿐. 설정 › 일반 › 업데이트에서 자동 확인 끄기 · 지금 확인
- 새 버전이 있으면: 상단 바 정보 아이콘에 점 · 아래 오른쪽 알림(버전마다 한 번) · 정보 창 링크 · 설정 줄 → 안내 창 [이 버전 건너뛰기] [나중에] [내려받기](이 PC 에 맞는 파일을 브라우저로)
- `minimumVersion` 보다 낮으면 '꼭 업데이트' (건너뛰기 없음, 켤 때마다 안내 창). `movedTo` 에 주소가 있으면 다음부터 그 주소 (1.0 때 회사 홈페이지로 옮길 때)
- 저장소: **`muplusAI/stillplus-releases`** (공개 — Releases 에 배포 파일, GitHub Pages 에 update.json), `muplusAI/stillplus` (비공개 — 소스 · Windows/Mac 빌드)

새 버전 내기:
1. `seoulstill/__init__.py` 의 `__version__` 올리기, `CHANGELOG.md`, `packaging/notes/<버전>.ko.txt` · `.en.txt`(앱 안내 창에 보이는 바뀐 점, 3~5줄)
2. `stillplus` 저장소 Actions '빌드 (Windows · Mac)' (또는 `v<버전>` 태그) → `StillPlus-<버전>-win-x64.zip` · `StillPlus-<버전>-mac-arm64.dmg`. PC 에서 `build.bat` 로 만들어도 같은 이름
3. 두 파일을 한 폴더(예: `release\<버전>`)에 모으고 `python tools/make_update_json.py --dir release\<버전>` → `update.json`(sha256 포함)
4. `stillplus-releases` 에 릴리스 `v<버전>` 만들고 두 파일 올리기 → **맨 마지막에** `update.json` 을 저장소 맨 위에 올림 (순서를 바꾸면 앱이 아직 없는 파일을 내려받으려 함)

## 디자인

화면 색·글자·컴포넌트 규칙은 [DESIGN.md](DESIGN.md), 시안은 Figma MUPLUS 팀 김진현 폴더의 **SeoulStill UI** 파일에 있어요 (Figma 파일 이름은 코드명 SeoulStill 그대로).
버전별로 무엇이 바뀌었는지는 [CHANGELOG.md](CHANGELOG.md) 에 적어요.

## 구조 (웹 화면 + 파이썬)

- `seoulstill/web/server.py`: 내 PC 안(127.0.0.1)에서만 열리고, 실행할 때마다 바뀌는 토큰이 없으면 요청을 받지 않음.
  `/api/<이름>` → `Backend.api_<이름>` (단계별: api_exif · api_files · api_edit · api_export · api_tools, Pro: `seoulstill/pro/web.py` 의 ProApi 가 앞에 섞임)
- `seoulstill/web/static/`: index.html · app.css · js/ (core · step1~5 · dialogs · presets · negative · memo)
- 보정 미리보기는 화면(캔버스)에서 바로 그리고, 내보낼 때는 파이썬(Pillow)이 같은 계산으로 원본에 적용
- 설정 › 일반: 언어, 화면 테마(어두운 화면 / 밝은 화면 / Windows 설정 따르기), 글자 크기, 작가 / 저작권
- 예전 Qt(PySide6) 화면 코드는 `_archive_qt/` 에 보관 (실행 · 빌드 · 테스트에 쓰이지 않음)

## 라이선스 · 상용 배포

- `build.bat`이 빌드 때마다 실제로 들어간 구성 요소의 라이선스 원문을 `dist\StillPlus\THIRD_PARTY_LICENSES`에 모으고(`tools\collect_licenses.py`), 이용약관 `EULA.txt`를 함께 넣습니다.
- 원문·고지문 원본은 `licenses\` (Artistic, PSF, ExifTool-NOTICE 등)
- `EULA.md`는 **초안** — `[ ]` 부분을 채우고 법률 검토 후 사용
- 앱 [정보] 창에서 라이선스 원문 폴더와 이용약관을 열 수 있습니다

## 다국어 (한국어 · English)

- **설정 › 일반 › 언어**에서 `시스템 언어 따르기 / 한국어 / English` 선택 → 앱이 다시 시작되며 적용 (설정 폴더 `settings.json`에 저장)
- 처음 실행 시 운영체제 언어가 한국어면 한국어, 그 밖에는 영어. 환경 변수 `STILLPLUS_LANG=en` 으로 강제할 수도 있음
- 번역은 `assets/locales/en.json` ({ "한국어 원문": "English" }) 한 곳
  - 파이썬: `tr("원문")`, 값이 들어가면 `tr("사진 {0}장").format(n)`
  - 화면(JS): `T("원문", 값…)`, 상수 목록은 `K("원문")`, index.html 의 한글은 시작할 때 자동 번역
- 문구를 추가·수정한 뒤:
  1. `python tools/i18n_wrap.py seoulstill` — 파이썬의 새 한글 문구를 자동으로 `tr()`로 감쌈
  2. `python tools/i18n_check.py --update` — en.json 에 빠진 문구(웹 화면 문구 포함)를 빈 값으로 추가 → 번역 입력
  3. `python tools/i18n_check.py` — 빠진 번역 · 자리표시 불일치 확인 (테스트에도 포함)
- 새 언어 추가: `assets/locales/<코드>.json` 을 만들고 `seoulstill/i18n.py` 의 `LANGUAGES`, `RESTART_TEXT`에 한 줄씩 추가

## 작업 흐름 (상단 단계 탭)

| 단계 | 내용 |
|---|---|
| 1 불러오기 · EXIF | 한 화면에서 불러오기와 EXIF 입력 (가운데 그리드 \| 표 · 오른쪽: 안 고르면 '정보 입력', 고르면 '사진 정보'). 사진을 고르는 건 '어느 사진을 고칠지'만 뜻하고, 이번 작업에서 뺄 사진은 **[제외]**로 표시. 프리셋(카메라·렌즈·필름), 프리셋 관리 창, 사진별 제목·등급·조리개·셔터·일시·메모, 쓰기 전 확인 창, ExifTool로 쓰기(원본 백업 선택) |
| 2 파일명 · 폴더 | 항목 조합 템플릿(촬영일 · 프레임 · 제목 · 필름 · 카메라 · 렌즈 · 원래 이름, 구분자 하이픈), 변경 미리보기, 충돌 검사, 연/월 · 연/날짜 · 연/롤 폴더 이동·복사 |
| 3 보정 | 수평(자동 · 미세 조정 · 격자 · 빈 모서리 잘라내기), 90° 회전 · 좌우 반전, 톤 · 커브(자동 레벨, RGB·R·G·B 커브, 검정/회색/흰점 스포이트), 색온도 · 채도, 설정 복사·붙여넣기. 값은 사진 폴더 `.stillplus.json`, 원본은 그대로 두고 내보낼 때 적용 |
| 4 내보내기 | 긴 변 리사이즈, JPEG/PNG/TIFF/WebP, 품질, 프리셋, EXIF 유지, 보정 적용, 저장 폴더 열기 |
| (다음 버전) 5 업로드 · 네거 변환 · 촬영 메모 | Pro — 꺼 둠 |

**[제외]**로 표시하지 않은 사진 전부가 작업 대상입니다. 상단 [작업 기록]에서 EXIF 쓰기 · 이름 변경 · 폴더 이동/복사 · 내보내기를 최근 것부터 되돌릴 수 있습니다.

### EXIF에 기록되는 위치 (Windows 탐색기 속성 기준)

| 입력 | 기록하는 태그 | 탐색기 |
|---|---|---|
| 제목 (롤 · 사진별) | XPTitle, ImageDescription, XMP dc:title | 제목 |
| 주제 | XPSubject, XMP dc:description | 주제 |
| 등급 ★0~5 | Rating, RatingPercent, XMP xmp:Rating | 등급 |
| 필름 (+증감) · 컷 메모 | XPComment, UserComment | 주석 |
| 필름 이름 | XPKeywords, XMP dc:subject | 태그 |

제목 · 주제를 비워 두고 쓰면 그 칸을 지웁니다 (예전 버전이 제목에 넣은 필름 이름도 정리됨). 등급은 '바꾸지 않음'이면 건드리지 않습니다.

### 촬영 메모 파일 형식 (CSV) — 다음 버전 Pro

```
번호,일시,조리개,셔터,위치,위도,경도,메모
1,2026-04-05 10:12,8,250,성수동 연무장길,37.544,127.055,빨간 문 앞
2,2026-04-05 10:14,5.6,1/125,서울숲,,,
```
제목은 영문(`n, datetime, f, shutter, place, lat, lon, note`)도 됩니다. 셔터 `250` 은 1/250 으로 읽습니다.

## 폴더 구조

```
seoulstill/
  __main__.py         python -m seoulstill → 웹 화면 앱
  paths.py            설정 폴더 · 환경 변수 · 키체인 이름 (예전 이름 호환)
  edition.py          판 구분 (Pro 기능 켜기/끄기)
  i18n.py             다국어 tr(), 언어 결정·저장
  core/               화면과 무관한 로직 (테스트 대상)
    models.py         Photo, 프리셋, RollInfo, FrameInfo, roll_to_tags()
    library.py        폴더 스캔
    exiftool.py       ExifTool 호출 (상시 실행, UTF-8 인자로 한글 경로 대응)
    rename.py         파일명 템플릿·일괄 변경
    organize.py       연/월 폴더 정리
    history.py        작업 기록 · 되돌리기
    curves.py         톤 커브 LUT, 자동 레벨, 스포이트
    imaging.py        사진별 보정 적용·리사이즈·내보내기
    sidecar.py        사진별 보정 값 저장 (.stillplus.json)
    presets.py        장비 프리셋 (사용자 설정 폴더 presets.json)
    license.py · negative.py · memo.py · naver_cafe.py · cloud.py   Pro (다음 버전)
  web/                서버 · API · static/ 화면
assets/               아이콘, 번역(locales/en.json)
tools/                i18n_wrap.py · i18n_check.py · collect_licenses.py
tests/                pytest
_archive_qt/          예전 Qt 화면 보관
```

## 테스트

```
pip install pytest
python -m pytest
```

## 다음 버전 (Pro) 준비

### 네이버 카페 연동 준비 (앱 공용 키)

1. [네이버 개발자센터](https://developers.naver.com) → 애플리케이션 등록
   - 사용 API: **카페**, **네이버 로그인** / 환경: **PC 웹**
   - 서비스 URL `http://localhost`, Callback URL `http://127.0.0.1:8765/callback`
2. `assets\naver_app.example.json`을 `assets\naver_app.json`으로 복사하고 Client ID·Secret 입력 → `build.bat`
3. '개발 중' 상태에서는 등록자와 **테스트 아이디**로 추가한 계정만 로그인 가능 (지인은 개발자센터에서 추가)
4. `naver_app.json`은 깃에 올리지 않습니다(.gitignore). 사용자가 자기 키를 쓰려면 설정 › 고급 › 네이버 앱 키

### Google Drive · Dropbox 연동 준비 (앱 공용 키)

1. Google: [Google Cloud 콘솔](https://console.cloud.google.com) → 프로젝트 → Google Drive API 사용 설정 → OAuth 동의 화면(범위 `drive.file`, `openid`, `email`) → 사용자 인증 정보 → **OAuth 클라이언트 ID · 데스크톱 앱**
   - `drive.file` 은 앱이 만든 파일만 다루는 범위라 Google의 엄격한 앱 심사 대상이 아님
   - 게시 전(테스트) 상태에서는 '테스트 사용자'로 추가한 계정만 로그인 가능
2. Dropbox: [Dropbox App Console](https://www.dropbox.com/developers/apps) → Create app → **Scoped access · App folder** → 권한 `files.content.write`, `files.content.read`, `sharing.write`, `account_info.read` → Redirect URI `http://127.0.0.1:8766/callback`
3. `assets\cloud_app.example.json` 을 `assets\cloud_app.json` 으로 복사해 Google client_id · client_secret, Dropbox app_key 입력 → `build.bat` (깃에는 올리지 않음)

### Pro 잠금 (라이선스)

- Pro 기능: 네거 변환, 5단계 업로드, 동기화, 촬영 메모 맞추기 — 화면은 `license.has_feature("upload")` 처럼 한 곳에만 묻는다 (`seoulstill/core/license.py`)
- **판매 시작 전에는 `ENFORCE = False` 라 모두 열려 있음.** 판매를 시작할 때 `True` 로 바꾸면 잠기고, 14일 체험 · 라이선스 키 입력 창이 뜬다
- 테스트: 환경 변수 `STILLPLUS_ENFORCE=1` (잠금 상태 보기), 키 만들기 `python -m seoulstill.pro.make_license_key 아무문자열`
- ⚠ 지금 키 확인은 오타를 거르는 임시 방식. 판매 전에 결제 대행사(Paddle · Lemon Squeezy 등) 라이선스 API로 온라인 확인 + 만료일이 들어간 서명 토큰으로 바꿔야 함 → `license.verify_online()`
- 동기화는 서버가 필요해 아직 '준비 중' (설정 › 동기화)
