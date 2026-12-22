"""이름 바꾸기(SeoulStill → Still+ / StillPlus) 점검: 아직 남은 예전 이름을 찾아 보여 준다.

사용:  python tools/name_check.py          → 남은 곳 목록, 없으면 "남은 곳 0"
       python tools/name_check.py --all    → 일부러 남겨 둔 곳(호환용)까지 함께

일부러 남겨 두는 것 (KEEP):
- 파이썬 패키지 이름 `seoulstill` (import · 폴더 · `-m seoulstill.web`) — 사용자에게 안 보임
- 예전 데이터를 읽기 위한 이름: 설정 폴더 `SeoulStill`, 사이드카 `.seoulstill.json`,
  환경 변수 `SEOULSTILL_*`, 키체인 `SeoulStill.*` — 줄에 `legacy` 또는 `예전` 이 있으면 호환 코드로 본다
- Figma 파일 이름(코드명 SeoulStill) — 줄에 `코드명` 이 있으면 건너뜀
- CHANGELOG 의 지난 버전 기록, 릴리스 노트(packaging/notes), 이 파일
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".venv", "dist", "build", "_archive_qt", "_archive_icon", "__pycache__", ".git", "vendor", "licenses",
             "film_ev_icon_set", "film_icon_set", "film_icon_set_2", "film_mu_icon_set"}
EXTS = {".py", ".js", ".html", ".css", ".json", ".md", ".bat", ".spec", ".command", ".txt", ".ini"}
OLD = re.compile(r"seoul\s?still|서울\s?스틸", re.I)
# 패키지 이름으로 쓰인 경우 (사용자에게 안 보임)
PKG = re.compile(r"(from|import)\s+\.*seoulstill|seoulstill[./\\](core|web|i18n|edition|__init__|assets|pro)|"
                 r"-m seoulstill|^\s*seoulstill/\s*$|i18n_wrap\.py seoulstill|['\"]seoulstill['\"]|ROOT / \"seoulstill\"|seoulstill\\web|logging\.getLogger\(\"seoulstill")
LEGACY = re.compile(r"legacy|예전|코드명|LEGACY|OLD_", re.I)


def scan(show_all: bool) -> int:
    left = kept = 0
    files = []
    for d, dirs, names in os.walk(ROOT):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not x.startswith("."))   # .venv · dist 등은 들어가지 않음
        files += [Path(d) / x for x in names if Path(x).suffix in EXTS]
    for f in sorted(files):
        if f.name in {"name_check.py"} or f.suffix == ".log":
            continue
        rel = f.relative_to(ROOT)
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        in_old_release = False
        for n, line in enumerate(lines, 1):
            if rel.name == "CHANGELOG.md" and line.startswith("## ["):
                in_old_release = not line.startswith("## [Unreleased]") and not any(v in line for v in ("0.4", "0.5"))
            if not OLD.search(line):
                continue
            keep = (bool(PKG.search(line)) and not re.search(r"SeoulStill", line) or bool(LEGACY.search(line)) or in_old_release
                    or rel.parts[:2] == ("packaging", "notes"))   # 릴리스 노트는 '이름이 바뀌었어요' 안내에 예전 이름이 나옴
            if keep:
                kept += 1
                if show_all:
                    print(f"  유지  {rel}:{n}  {line.strip()[:110]}")
            else:
                left += 1
                print(f"  남음  {rel}:{n}  {line.strip()[:110]}")
    print(f"\n남은 곳 {left} · 일부러 둔 곳 {kept}")
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(scan("--all" in sys.argv))
