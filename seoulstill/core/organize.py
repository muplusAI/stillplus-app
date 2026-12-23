"""연/월 폴더 정리."""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from .models import Photo, RollInfo
from ..i18n import tr
from .fsops import retry

STRUCTURES: dict[str, str] = {
    "ym": tr("연 / 월  (2026/04)"),
    "ymd": tr("연 / 날짜  (2026/2026-04-05)"),
    "yroll": tr("연 / 롤  (2026/2026-04-05_Ektar100)"),
}


@dataclass
class MovePlan:
    src: Path
    dst: Path


def _date(photo: Photo, basis: str, roll: RollInfo | None = None):
    """촬영일 기준: 사진에 따로 넣은 날짜 → 1단계 롤 촬영일 → EXIF 촬영일 (파일명 '촬영일' 항목 · EXIF 쓰기와 같은 순서)."""
    if basis == "shot":
        return photo.own_date or (roll.start if roll else None) or photo.shot_date
    return photo.mtime.date()


def roll_folder_name(roll_date, roll: RollInfo | None) -> str:
    """롤 폴더 이름 = 첫 촬영일 + 필름 (예: 2026-04-05_Ektar100). 롤 번호는 쓰지 않는다."""
    film = roll.film.name.replace(" ", "") if roll and roll.film else ""
    for make in ("Kodak", "Fujifilm", "Fuji", "Ilford"):
        if film.lower().startswith(make.lower()) and len(film) > len(make):
            film = film[len(make):]
            break
    return "_".join(x for x in [roll_date.isoformat() if roll_date else "", film] if x) or tr("롤미지정")


def target_dir(photo: Photo, dest_root: Path, structure: str, basis: str = "shot", roll: RollInfo | None = None,
               roll_date=None) -> Path | None:
    d = _date(photo, basis, roll)
    if d is None:
        return None
    if structure == "ym":
        return dest_root / f"{d.year}" / f"{d.month:02d}"
    if structure == "ymd":
        return dest_root / f"{d.year}" / d.isoformat()
    if structure == "yroll":
        rd = roll_date or d
        return dest_root / f"{rd.year}" / roll_folder_name(rd, roll)
    raise KeyError(structure)


def plan_moves(photos: list[Photo], dest_root: str | Path, structure: str = "ym", basis: str = "shot", roll: RollInfo | None = None):
    """(이동 계획, 날짜가 없어 제외된 사진) 반환."""
    dest_root = Path(dest_root)
    plans, missing = [], []
    dates = [d for d in (_date(p, basis, roll) for p in photos) if d]
    roll_date = (roll.start if roll and roll.start and basis == "shot" else None) or (min(dates) if dates else None)
    for p in photos:
        t = target_dir(p, dest_root, structure, basis, roll, roll_date)
        if t is None:
            missing.append(p)
        else:
            plans.append(MovePlan(p.path, t / p.name))
    return plans, missing


def apply_moves(plans: list[MovePlan], copy: bool = False) -> list[tuple[Path, Path]]:
    journal = []
    for pl in plans:
        pl.dst.parent.mkdir(parents=True, exist_ok=True)
        if pl.dst.exists():
            raise FileExistsError(pl.dst)
        retry(shutil.copy2 if copy else shutil.move, str(pl.src), str(pl.dst))
        journal.append((pl.dst, pl.src))
    return journal


def summarize(plans: list[MovePlan], dest_root: str | Path) -> dict[str, int]:
    """미리보기용: 상대 폴더 -> 장수."""
    dest_root = Path(dest_root)
    out: dict[str, int] = {}
    for pl in plans:
        key = pl.dst.parent.relative_to(dest_root).as_posix()
        out[key] = out.get(key, 0) + 1
    return dict(sorted(out.items()))
