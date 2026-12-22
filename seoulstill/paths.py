"""앱 이름이 들어가는 사용자 PC 위치 한 곳 — 설정 폴더 · 환경 변수 · 키체인 이름.

0.4.0 에서 예전 이름 SeoulStill → Still+ (풀어 쓴 이름 StillPlus) 로 바뀌었다.
예전 이름으로 남아 있는 데이터도 계속 쓸 수 있게 여기서 새 이름을 먼저 보고, 없으면 예전 이름을 본다.
(표준 라이브러리만 쓴다 — i18n · core.presets 둘 다 여기서 가져가므로 순환 import 가 생기면 안 됨)
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_DIR = "StillPlus"
LEGACY_APP_DIR = "SeoulStill"            # legacy: 0.3.x 이전 설정 폴더
ENV_PREFIX = "STILLPLUS_"
LEGACY_ENV_PREFIX = "SEOULSTILL_"        # legacy: 예전 환경 변수
KEYRING_PREFIX = "StillPlus."
LEGACY_KEYRING_PREFIX = "SeoulStill."    # legacy: 예전 키체인 이름


def env(name: str, default: str = "") -> str:
    """STILLPLUS_<name> 을 먼저 보고, 없으면 예전 SEOULSTILL_<name> (legacy)."""
    v = os.environ.get(ENV_PREFIX + name)
    if v is None:
        v = os.environ.get(LEGACY_ENV_PREFIX + name)
    return default if v is None else v


def _config_base() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))


def config_dir(create: bool = True) -> Path:
    """사용자 설정 폴더 (…/StillPlus). 처음 쓸 때 새 폴더가 없고 예전 폴더가 있으면 통째로 복사해 온다.
    예전 폴더는 지우지 않는다 (0.3.x 로 되돌아가도 그대로 쓸 수 있게)."""
    base = _config_base()
    d = base / APP_DIR
    if not d.exists():
        old = base / LEGACY_APP_DIR      # legacy
        if old.is_dir():
            try:
                shutil.copytree(old, d)
            except OSError:
                pass                      # 복사가 실패해도 앱은 빈 설정으로 시작
    if create:
        d.mkdir(parents=True, exist_ok=True)
    return d


def keyring_name(service: str) -> str:
    return KEYRING_PREFIX + service


def keyring_get(kr, service: str, user: str):
    """새 이름에서 읽고, 없으면 예전 이름에서 읽어 새 이름으로 옮긴다 (legacy)."""
    raw = kr.get_password(keyring_name(service), user)
    if raw is not None:
        return raw
    old = LEGACY_KEYRING_PREFIX + service    # legacy
    raw = kr.get_password(old, user)
    if raw is not None:
        try:
            kr.set_password(keyring_name(service), user, raw)
            kr.delete_password(old, user)
        except Exception:  # noqa: BLE001
            pass
    return raw
