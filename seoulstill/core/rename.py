"""파일명 템플릿과 일괄 변경."""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from .models import Photo, RollInfo, is_scanner
from ..i18n import tr
from .fsops import retry

TOKENS: dict[str, str] = {
    "date": tr("촬영일"),
    "frame": tr("프레임"),      # 사진 순서 번호 (예전 '순번'과 같은 값이라 하나로 합침)
    "title": tr("제목"),
    "film": tr("필름"),
    "camera": tr("카메라"),
    "lens": tr("렌즈"),
    "orig": tr("원래 이름"),
}
TITLE_MAX = 40   # 제목이 길면 파일명이 너무 길어지지 않게 자름

_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _clean(s: str) -> str:
    """파일명에 못 쓰는 문자 제거, 공백 제거."""
    return _INVALID.sub("", s).replace(" ", "").strip(".")


def token_value(token: str, photo: Photo, index: int, roll: RollInfo | None = None, total: int = 0) -> str:
    """total = 이번에 이름을 바꾸는 사진 수. 프레임 번호 자릿수를 정한다 (99장까지 01, 100장부터 001)."""
    roll = roll or RollInfo()
    if token == "date":
        d = photo.own_date or roll.start or photo.shot_date or photo.mtime.date()
        return d.strftime("%Y%m%d")
    if token in ("frame", "seq"):          # 'seq'(순번)는 예전 이름 — 프레임과 같음
        width = max(2, len(str(total or index + 1)))
        return f"{index + 1:0{width}d}"
    if token == "title":
        # 사진별 제목 → 롤 제목 → 파일에 이미 있는 제목
        t = str(photo.own_title or roll.title or photo.exif.get("XPTitle") or photo.exif.get("Title") or "")
        t = re.sub(r"\s+", "_", _INVALID.sub("", t).strip())       # 공백은 '_' 로 (봄 산책 → 봄_산책)
        return t[:TITLE_MAX].strip("._")
    if token == "film":
        if not roll.film:
            return ""
        name = roll.film.name
        for make in (roll.film.make, "Kodak", "Ilford", "Fujifilm", "Fuji"):
            if make and name.lower().startswith(make.lower() + " "):
                name = name[len(make):]
                break
        return _clean(name)
    if token == "camera":
        model = str((roll.camera.name if roll.camera else "") or ("" if is_scanner(photo.exif) else photo.exif.get("Model")) or "")
        make = str((roll.camera.make if roll.camera else "") or photo.exif.get("Make") or "")
        if make and model.lower().startswith(make.lower() + " "):      # 파일명은 짧게: Leica M6 → M6
            model = model[len(make):]
        return _clean(str(model))
    if token == "lens":
        if roll.lens and roll.lens.focal_length:
            return f"{roll.lens.focal_length:g}mm"
        return _clean(roll.lens.name) if roll.lens else ""
    if token == "orig":
        return photo.stem
    raise KeyError(token)


def name_parts(tokens: list[str], sep: str, photo: Photo, index: int, roll: RollInfo | None = None,
               total: int = 0) -> list[tuple[str, str]]:
    """새 이름을 (글자, 항목) 조각으로 — 화면에서 항목마다 색을 칠할 때 쓴다.
    구분자 · 확장자는 항목 ''. 항목 값이 모두 비면 원래 이름('orig')."""
    vals = [(v, t) for v, t in ((token_value(t, photo, index, roll, total), t) for t in tokens) if v]
    if not vals:
        vals = [(photo.stem, "orig")]
    out: list[tuple[str, str]] = []
    for i, (v, t) in enumerate(vals):
        if i and sep:
            out.append((sep, ""))
        out.append((v, t))
    out.append((photo.path.suffix.lower(), ""))
    return out


def build_name(tokens: list[str], sep: str, photo: Photo, index: int, roll: RollInfo | None = None,
               total: int = 0) -> str:
    return "".join(s for s, _t in name_parts(tokens, sep, photo, index, roll, total))


@dataclass
class RenamePlan:
    src: Path
    dst: Path

    @property
    def changed(self) -> bool:
        return self.src != self.dst


def plan_renames(photos: list[Photo], tokens: list[str], sep: str = "_", roll: RollInfo | None = None,
                 roll_photos: list[Photo] | None = None):
    """(계획 목록, 충돌 목록)을 돌려준다. 실제 파일은 건드리지 않는다.
    roll_photos = 롤 전체 사진(제외한 것 포함). 주면 '프레임' 번호를 롤 안 순서로 매겨, 몇 장을 제외해도
    필름의 실제 컷 번호와 맞는다 (07 을 빼도 08 은 08)."""
    order = roll_photos or photos
    pos = {id(p): i for i, p in enumerate(order)}
    n = len(order)
    plans = [RenamePlan(p.path, p.path.with_name(build_name(tokens, sep, p, pos.get(id(p), i), roll, n)))
             for i, p in enumerate(photos)]
    sources = {pl.src for pl in plans}
    seen: dict[Path, int] = {}
    conflicts: list[Path] = []
    for pl in plans:
        key = Path(str(pl.dst).lower())
        seen[key] = seen.get(key, 0) + 1
        if seen[key] == 2:
            conflicts.append(pl.dst)
        elif pl.dst.exists() and pl.dst not in sources:
            conflicts.append(pl.dst)
    return plans, conflicts


def apply_renames(plans: list[RenamePlan]) -> list[tuple[Path, Path]]:
    """두 단계(임시 이름 → 최종 이름)로 바꿔 A↔B 맞바꿈도 안전하게 처리.
    되돌리기용 (새 경로, 원래 경로) 목록을 돌려준다."""
    todo = [p for p in plans if p.changed]
    tag = uuid.uuid4().hex[:8]
    temps = []
    for i, pl in enumerate(todo):
        tmp = pl.src.with_name(f".ss_tmp_{tag}_{i}{pl.src.suffix}")
        retry(pl.src.rename, tmp)
        temps.append((tmp, pl))
    journal = []
    for tmp, pl in temps:
        retry(tmp.rename, pl.dst)
        journal.append((pl.dst, pl.src))
    return journal


def undo_renames(journal: list[tuple[Path, Path]]) -> None:
    apply_renames([RenamePlan(new, old) for new, old in journal])
