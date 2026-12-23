"""별도 창 기능: 프리셋 관리 · 네거 변환 (Pro) · 앱 정보."""
from __future__ import annotations

import platform
import sys
from pathlib import Path

from .. import __app_name__, __contact__, __copyright__, __homepage__, __version__
from ..core.models import FILM_KINDS, FORMATS, RollInfo, roll_to_tags, tag_text
from ..core.presets import KINDS, PresetStore, config_dir, parse
from ..i18n import tr

# ---------------------------------------------------------------- 프리셋 관리
# (속성, 라벨, 종류, 옵션, 도움말) — Qt 판 preset_dialog.SPECS 와 같다
SPECS = {
    "cameras": [
        ("name", tr("이름"), "text", None, tr("목록에 보이고, 사진 EXIF 의 카메라 이름으로 기록돼요")),
        ("make", tr("제조사"), "text", None, tr("예: Nikon")),
        ("mount", tr("렌즈 마운트"), "mount", None, tr("같은 마운트 렌즈만 골라 보여 줍니다")),
        ("format", tr("필름 포맷"), "choice", "formats", tr("35mm 환산 초점거리 계산에 사용")),
        ("serial", tr("바디 시리얼"), "text", None, tr("선택 사항")),
    ],
    "lenses": [
        ("name", tr("이름"), "text", None, tr("목록에 보이고, 사진 EXIF 의 렌즈 이름으로 기록돼요")),
        ("make", tr("제조사"), "text", None, tr("예: Nikon")),
        ("focal_length", tr("초점거리 (mm)"), "float", None, tr("줌 렌즈는 비워 두고, 사진별 초점거리는 표 보기에서 넣으세요")),
        ("max_aperture", tr("최대 개방 f/"), "float", None, tr("예: 1.4")),
        ("mount", tr("마운트"), "mount", None, tr("비우면 모든 카메라에 표시")),
        ("serial", tr("렌즈 시리얼"), "text", None, tr("선택 사항")),
    ],
    "films": [
        ("name", tr("이름"), "text", None, tr("예: Kodak Portra 400")),
        ("make", tr("제조사"), "text", None, tr("파일명 '필름' 항목에서 제조사를 뺄 때 사용")),
        ("iso", tr("박스 감도 (ISO)"), "int", None, tr("증감 현상은 EXIF 입력 화면의 '노출 ISO'로")),
        ("kind", tr("종류"), "choice", "film_kinds", ""),
    ],
    "kits": [
        ("name", tr("조합 이름"), "text", None, tr("예: 주말 산책 FM2")),
        ("camera", tr("카메라"), "ref:cameras", None, ""),
        ("lens", tr("렌즈"), "ref:lenses", None, ""),
        ("film", tr("필름"), "ref:films", None, ""),
        ("iso", tr("노출 ISO (증감)"), "int", None, tr("박스 감도 그대로 쓰면 필름 ISO와 같게 두세요")),
    ],
}
REQUIRED = {"cameras": ["name"], "lenses": ["name"],
            "films": ["name", "iso", "kind"], "kits": ["name", "camera", "film"]}
# 마운트 고르기 목록 — 이미 쓰고 있는 마운트가 먼저, 그 아래 이것들
MOUNTS = ["Nikon F", "Canon FD", "Canon EF", "Leica M", "Leica L39", "Leica R", "Minolta SR", "Olympus OM", "Pentax K", "M42",
          "Contax/Yashica", "Contax G", "Konica AR", "Hasselblad V", "Mamiya RB", "Mamiya RZ", "Mamiya 645", "Mamiya 7",
          "Pentax 645", "Pentax 67", "Bronica SQ", "Bronica ETR"]
TITLES = {"cameras": tr("카메라"), "lenses": tr("렌즈"), "films": tr("필름"), "kits": tr("내 조합")}
NEW = {"cameras": tr("새 카메라"), "lenses": tr("새 렌즈"), "films": tr("새 필름"), "kits": tr("새 조합")}

# ---------------------------------------------------------------- 정보
LICENSES = [
    ("pywebview", "BSD 3-Clause", tr("화면 창 (웹 화면을 앱 창으로)"), "https://github.com/r0x0r/pywebview/blob/master/LICENSE"),
    *([("WebKit (WKWebView)", "BSD · LGPL", tr("화면 그리기 엔진 (macOS 내장)"), "https://webkit.org/licensing-webkit/"),
       ("PyObjC", "MIT", tr("macOS 창 연결"), "https://github.com/ronaldoussoren/pyobjc/blob/master/LICENSE.txt")]
      if sys.platform == "darwin" else
      [("Microsoft Edge WebView2", tr("Microsoft 소프트웨어 사용 조건"), tr("화면 그리기 엔진 (Windows 내장)"),
        "https://developer.microsoft.com/microsoft-edge/webview2/"),
       ("pythonnet · clr_loader", "MIT", tr("Windows 창 연결"), "https://github.com/pythonnet/pythonnet/blob/master/LICENSE")]),
    ("bottle · proxy_tools", "MIT", tr("pywebview 보조 라이브러리"), "https://github.com/bottlepy/bottle/blob/master/LICENSE"),
    ("Pillow", "MIT-CMU (HPND)", tr("이미지 처리 · 보정 · 내보내기"), "https://github.com/python-pillow/Pillow/blob/main/LICENSE"),
    ("ExifTool (Phil Harvey)", "Perl Artistic / GPL", tr("EXIF 읽기 · 쓰기"), "https://exiftool.org/#license"),
    ("requests", "Apache 2.0", tr("네이버 카페 통신"), "https://github.com/psf/requests/blob/main/LICENSE"),
    ("keyring", "MIT", tr("로그인 정보 안전 보관"), "https://github.com/jaraco/keyring/blob/main/LICENSE"),
    ("certifi", "MPL 2.0", tr("인증서 목록"), "https://github.com/certifi/python-certifi/blob/master/LICENSE"),
    ("OpenSSL", "Apache 2.0", tr("암호화 통신 (Python 포함)"), "https://www.openssl.org/source/license.html"),
    ("Python", "PSF License", tr("실행 환경"), "https://docs.python.org/3/license.html"),
    ("Pretendard", "SIL OFL 1.1", tr("화면 글꼴"), "https://github.com/orioncactus/pretendard/blob/main/LICENSE"),
    ("JetBrains Mono", "SIL OFL 1.1", tr("숫자 · 파일명 글꼴"), "https://github.com/JetBrains/JetBrainsMono/blob/master/OFL.txt"),
    ("PyInstaller", tr("GPL v2 + 부트로더 예외"), tr("실행 파일 만들기"), "https://pyinstaller.org/en/stable/license.html"),
    (tr("기타 (urllib3, idna 등)"), "MIT · BSD", tr("보조 라이브러리"), ""),
]


def _bundle_path(name_frozen: str, name_dev: str) -> Path:
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        if sys.platform == "darwin" and exe_dir.name == "MacOS":   # Still+.app/Contents/MacOS → Contents/Resources
            return exe_dir.parent / "Resources" / name_frozen
        return exe_dir / name_frozen
    return Path(__file__).resolve().parents[2] / name_dev


class ToolsApi:
    def _pro_about_rows(self) -> list:     # Pro(seoulstill/pro/web.py)가 덮어씀
        return []

    # ============================================================ 프리셋 관리
    def api_presets_get(self, _):
        return {"store": self.presets.to_dict(),
                "specs": {k: [{"attr": a, "label": lab, "type": t, "opts": o, "tip": tip} for a, lab, t, o, tip in v]
                          for k, v in SPECS.items()},
                "required": REQUIRED, "titles": TITLES, "new": NEW, "mounts": MOUNTS,
                "formats": [[k, v[0]] for k, v in FORMATS.items()],
                "film_kinds": [[k, v] for k, v in FILM_KINDS.items()]}

    def api_presets_tags(self, req):
        """편집 중인 프리셋 하나가 기록하는 EXIF (저장 전 값으로)."""
        store = PresetStore.__new__(PresetStore)
        store._set(parse(req.get("store") or {}))
        kind, d = req["kind"], req.get("item") or {}
        items = parse({kind: [d]})[kind]
        if not items:
            return {"tags": []}
        x = items[0]
        roll = RollInfo()
        if kind == "cameras":
            roll.camera = x
        elif kind == "lenses":
            roll.lens = x
        elif kind == "films":
            roll.film = x
        else:
            roll.camera, roll.lens, roll.film = store.camera(x.camera), store.lens(x.lens), store.film(x.film)
            roll.exposure_iso = x.iso
        return {"tags": [[k, tag_text(k, v)] for k, v in roll_to_tags(roll).items()]}

    def api_presets_save(self, req):
        self.presets.restore(req["store"])
        self.presets.save()
        return {"presets": self.presets_json()}

    def api_presets_import(self, req):
        path = self._dialog("open", "", (tr("프리셋 (*.json)"),))
        if not path:
            return {"cancel": True}
        tmp = PresetStore.__new__(PresetStore)
        tmp._set(parse(req.get("store") or {}))
        try:
            added = tmp.import_from(path)
        except Exception as e:  # noqa: BLE001
            return {"error": tr("가져오기 실패") + f": {e}"}
        text = " · ".join(tr("{0} {1}개").format(TITLES[k], n) for k, n in added.items())
        return {"store": tmp.to_dict(), "msg": tr("추가됨: {0}").format(text)}

    def api_presets_export(self, req):
        path = self._dialog("save", "", (tr("프리셋 (*.json)"),), "stillplus_presets.json")
        if not path:
            return {"cancel": True}
        tmp = PresetStore.__new__(PresetStore)
        tmp._set(parse(req.get("store") or {}))
        tmp.export_to(path)
        return {"msg": tr("저장했어요: {0}").format(path)}

    # ============================================================ 도움말
    def api_help_info(self, _):
        """도움말에 넣을 이 PC 의 값 (설정 폴더 · 실행 기록 위치 · 문의 메일 · 릴리스 페이지)."""
        from .__main__ import _log_path
        try:
            log = str(_log_path())
        except Exception:  # noqa: BLE001
            log = ""
        return {"config": str(config_dir()), "log": log, "contact": __contact__,
                "mail_subject": f"[{__app_name__} {__version__}] " + tr("문의"),
                "releases": "https://github.com/muplusAI/stillplus-releases/releases"}

    # ============================================================ 정보
    def api_about(self, _):
        import PIL
        from ..edition import PRO_ENABLED
        rows = [(tr("버전"), __version__, True),
                (tr("운영체제"), f"{platform.system()} {platform.release()} ({platform.machine()})", True),
                ("Python", platform.python_version(), True)]
        try:
            import webview
            rows.append(("pywebview", getattr(webview, "__version__", "") or tr("설치됨"), True))
        except Exception:  # noqa: BLE001
            rows.append(("pywebview", tr("없음 (브라우저로 실행 중)"), False))
        rows.append(("Pillow", PIL.__version__, True))
        if self.et:
            try:
                rows.append(("ExifTool", tr("{0} 연결됨").format(self.et.version()), True))
            except Exception:  # noqa: BLE001
                rows.append(("ExifTool", tr("실행 오류"), False))
        else:
            rows.append(("ExifTool", tr("없음 — EXIF 읽기/쓰기 불가 (vendor 폴더 확인)"), False))
        if PRO_ENABLED:
            rows += self._pro_about_rows()
        rows.append((tr("설정 폴더"), str(config_dir()), True))
        rows.append((tr("실행 방식"), tr("exe (빌드됨)") if getattr(sys, "frozen", False) else tr("Python 소스"), True))
        # 정보 창 '소개'의 단계 카드: 이름 · 설명 · 아이콘 · Pro 여부 (무료판은 4단계)
        steps = [{"name": "EXIF", "icon": "type", "pro": False,
                  "desc": tr("카메라 · 렌즈 · 필름 프리셋, 사진별 값 수정, 네거 변환") if PRO_ENABLED
                  else tr("스캔 폴더 불러오기, 카메라 · 렌즈 · 필름 프리셋, 사진별 값 수정")},
                 {"name": tr("파일명 · 폴더"), "icon": "folder", "pro": False, "desc": tr("이름 규칙, 연 · 월 폴더 정리")},
                 {"name": tr("보정"), "icon": "sliders", "pro": False, "desc": tr("수평, 자동 레벨, 커브, 스포이트")},
                 {"name": tr("내보내기"), "icon": "download", "pro": False, "desc": tr("크기 변환, EXIF 유지")}]
        if PRO_ENABLED:
            steps.append({"name": tr("업로드"), "icon": "upload", "pro": True, "desc": tr("네이버 카페 · Google Drive · Dropbox")})
        pro_only = {"requests", "keyring", "certifi"}   # 업로드 부품 (무료판으로 빌드하면 없음)
        licenses = [list(x) for x in LICENSES if PRO_ENABLED or x[0] not in pro_only]
        return {"name": __app_name__, "version": __version__, "tagline": tr("필름 스캔을 위한 사진 관리 앱"),
                "copyright": __copyright__, "contact": __contact__, "homepage": __homepage__,
                "rows": [[k, v, ok] for k, v, ok in rows], "steps": steps,
                "licenses": licenses, "config": str(config_dir()),
                "license_dir": str(_bundle_path("THIRD_PARTY_LICENSES", "licenses")),
                "eula": str(_bundle_path("EULA.txt", "EULA.md")),
                "info": "\n".join([tr("{0} 정보").format(__app_name__)] + [f"- {k}: {v}" for k, v, _ in rows])}
