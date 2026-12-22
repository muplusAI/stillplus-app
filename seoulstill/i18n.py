"""다국어 지원 (한국어 원문 → 번역 카탈로그).

화면 문구는 한국어 원문을 그대로 키로 쓰고 `tr("원문")` 으로 감싼다.
번역은 assets/locales/<언어>.json  { "한국어 원문": "번역" } 에 있고, 없는 문구는 원문이 그대로 나온다.
값이 들어가는 문구는  tr("사진 {0}장").format(n)  처럼 번호 자리표시를 쓴다 (번역에서 순서를 바꿀 수 있게).

언어는 앱 시작 때 한 번 정한다 (화면 문구 일부가 모듈을 불러올 때 만들어지므로, 바꾸면 다시 시작):
  1) 환경 변수 STILLPLUS_LANG (ko / en, 예전 이름 SEOULSTILL_LANG 도 받음)
  2) 사용자 설정 폴더의 settings.json  {"language": "ko" | "en" | "system"}
  3) 운영체제 언어 — 한국어면 ko, 아니면 en
"""
from __future__ import annotations

import json
import locale
import os
import sys
from pathlib import Path

from . import paths as _paths

LANGUAGES: dict[str, str] = {"ko": "한국어", "en": "English"}
SOURCE_LANG = "ko"
_SETTINGS = "settings.json"


def _config_dir() -> Path:
    # core.presets.config_dir 와 같은 위치 (paths 는 표준 라이브러리만 써서 순환 import 없음)
    return _paths.config_dir()


def _locales_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return base / "assets" / "locales"


def _settings() -> dict:
    try:
        return json.loads((_config_dir() / _SETTINGS).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def saved_choice() -> str:
    """설정에 저장된 선택: 'ko' / 'en' / 'system'."""
    v = _settings().get("language", "system")
    return v if v in LANGUAGES or v == "system" else "system"


def save_choice(choice: str) -> None:
    set_setting("language", choice)


def setting(key: str, default=None):
    """settings.json 의 일반 설정 값 (언어 외: 마지막 폴더 열기 등)."""
    return _settings().get(key, default)


def set_setting(key: str, value) -> None:
    d = _config_dir()
    d.mkdir(parents=True, exist_ok=True)
    s = _settings()
    s[key] = value
    (d / _SETTINGS).write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")


def system_language() -> str:
    names: list[str] = []
    try:
        from PySide6.QtCore import QLocale
        names += [QLocale.system().name(), *QLocale.system().uiLanguages()]
    except Exception:  # noqa: BLE001
        pass
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if os.environ.get(var):
            names.append(os.environ[var])
    try:
        names.append(locale.getlocale()[0] or "")
    except Exception:  # noqa: BLE001
        pass
    for n in names:
        n = (n or "").lower()
        if n.startswith("ko") or n.startswith("korean"):
            return "ko"
    return "en" if any(names) else SOURCE_LANG


def resolve_language() -> str:
    env = _paths.env("LANG").lower()[:2]
    if env in LANGUAGES:
        return env
    choice = saved_choice()
    return choice if choice in LANGUAGES else system_language()


def load_catalog(lang: str) -> dict[str, str]:
    if lang == SOURCE_LANG:
        return {}
    try:
        data = json.loads((_locales_dir() / f"{lang}.json").read_text(encoding="utf-8"))
        return {k: v for k, v in data.items() if isinstance(v, str) and v and not k.startswith("@")}
    except Exception:  # noqa: BLE001
        return {}


LANG = resolve_language()
_CATALOG = load_catalog(LANG)


def tr(text: str) -> str:
    """화면 문구 번역. 카탈로그에 없으면 원문(한국어)을 돌려준다."""
    return _CATALOG.get(text, text)


def set_language(lang: str) -> None:
    """테스트·도구용: 현재 프로세스의 번역 언어를 바꾼다 (이미 만든 화면/상수에는 반영 안 됨)."""
    global LANG, _CATALOG
    LANG = lang if lang in LANGUAGES else SOURCE_LANG
    _CATALOG = load_catalog(LANG)


# 언어를 바꿀 때 보여 줄 안내 — 새로 고른 언어로 보여 준다 (카탈로그가 아직 이전 언어이므로 따로 둠)
RESTART_TEXT: dict[str, tuple[str, str, str, str]] = {
    # (제목, 본문, 지금 다시 시작, 나중에)
    "ko": ("언어 변경", "언어를 바꾸려면 앱을 다시 시작해야 합니다.\n지금 다시 시작할까요? (작업 중인 보정 값은 저장됩니다)",
           "지금 다시 시작", "나중에"),
    "en": ("Language", "Still+ needs to restart to change the language.\nRestart now? (Your adjustments are saved.)",
           "Restart now", "Later"),
}


def restart_command(extra_args: list[str] | None = None) -> tuple[str, list[str], str]:
    """(프로그램, 인자, 작업 폴더) — 앱을 같은 방식으로 다시 실행하기 위한 명령."""
    args = [a for a in sys.argv[1:] if a.startswith("-")] + (extra_args or [])
    if getattr(sys, "frozen", False):
        return sys.executable, args, str(Path(sys.executable).parent)
    root = Path(__file__).resolve().parents[1]
    return sys.executable, ["-m", "seoulstill", *args], str(root)
