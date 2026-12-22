"""assets 폴더의 파일 찾기 (개발 중 실행 / PyInstaller로 빌드한 exe 모두)."""
from __future__ import annotations

import sys
from pathlib import Path


def asset(name: str) -> Path | None:
    roots = [Path(__file__).resolve().parents[1]]
    if getattr(sys, "frozen", False):
        roots.insert(0, Path(getattr(sys, "_MEIPASS", "")))
    for r in roots:
        p = r / "assets" / name
        if p.exists():
            return p
    return None
