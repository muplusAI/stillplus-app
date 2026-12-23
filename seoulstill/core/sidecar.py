"""사진별 보정 값 · 1단계에서 넣은 값(롤 · 사진별 · 제외)을 사진 폴더의 .stillplus.json 에 저장 (원본 파일은 건드리지 않음).

예전 이름(SeoulStill 시절)의 사이드카만 있는 폴더도 그대로 읽고, 저장할 때 새 이름으로 옮긴다
(새 파일 쓰기가 성공한 뒤에만 예전 파일을 지움)."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from .fsops import retry
from .imaging import Adjust
from .models import Photo

FILENAME = ".stillplus.json"
LEGACY_FILENAME = ".seoulstill.json"   # legacy: 0.3.x 이전 이름


def path_of(folder: Path) -> Path:
    """그 폴더에서 지금 읽을 사이드카 — 새 이름이 있으면 새 이름, 없고 예전 것만 있으면 예전 것."""
    folder = Path(folder)
    new = folder / FILENAME
    if new.exists():
        return new
    old = folder / LEGACY_FILENAME   # legacy
    return old if old.exists() else new


def load_into(photos: list[Photo]) -> dict[int, dict]:
    """각 사진 폴더의 사이드카를 읽어 photo.adjust · photo.excluded 를 채운다.
    저장해 둔 사진별 값이 있으면 {사진 순서: 값} 으로 돌려준다."""
    cache: dict[Path, dict] = {}
    frames: dict[int, dict] = {}
    for i, p in enumerate(photos):
        folder = p.path.parent
        if folder not in cache:
            cache[folder] = _read(folder)
        doc = cache[folder]
        d = (doc.get("adjust") or {}).get(p.name)
        if d:
            p.adjust = Adjust.from_dict(d)
        p.excluded = p.name in (doc.get("excluded") or [])
        fr = (doc.get("frames") or {}).get(p.name)
        if isinstance(fr, dict):
            frames[i] = fr
    return frames


def save(photos: list[Photo], frames: list[dict] | None = None) -> None:
    """사진이 있는 폴더마다 보정 · 제외 (frames 를 주면 사진별 값도) 를 기록한다. 남길 것이 없으면 파일을 지운다.
    같은 폴더에 있는 다른 롤 사진의 값은 그대로 둔다 (연 · 월 폴더로 모은 경우)."""
    by_folder: dict[Path, list[int]] = defaultdict(list)
    for i, p in enumerate(photos):
        by_folder[p.path.parent].append(i)
    for folder, idx in by_folder.items():
        doc = _read(folder)
        mine = {photos[i].name for i in idx}

        def others(names):
            return [n for n in names if n not in mine and (folder / n).exists()]
        doc["version"] = 1
        old = doc.get("adjust") or {}
        doc["adjust"] = {**{n: old[n] for n in others(old)},
                         **{photos[i].name: photos[i].adjust.to_dict() for i in idx
                            if photos[i].adjust is not None and not photos[i].adjust.is_identity()}}
        doc["excluded"] = others(doc.get("excluded") or []) + [photos[i].name for i in idx if photos[i].excluded]
        if frames is not None:
            old = doc.get("frames") or {}
            doc["frames"] = {**{n: old[n] for n in others(old)}, **{photos[i].name: frames[i] for i in idx}}
        _write(folder, doc)


def _read(folder: Path) -> dict:
    f = path_of(folder)
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except (OSError, ValueError):
        return {}


def _write(folder: Path, doc: dict) -> None:
    """새 이름으로 쓰고, 성공하면 예전 이름 파일을 지운다.
    남길 내용이 하나도 없으면 파일을 지운다 (예전 이름 파일도)."""
    folder = Path(folder)
    new, old = folder / FILENAME, folder / LEGACY_FILENAME   # legacy
    try:
        if any(doc.get(k) for k in ("adjust", "uploads", "history", "frames", "excluded", "roll")):
            doc = {k: v for k, v in doc.items() if v or k not in ("excluded", "frames", "roll")}
            tmp = folder / (FILENAME + ".tmp")       # 쓰다가 꺼져도 예전 값이 남게: 임시 파일에 쓴 뒤 바꿔치기
            tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
            retry(tmp.replace, new)
        elif new.exists():
            new.unlink()
    except OSError:
        return                       # 새 파일을 못 썼으면 예전 파일은 그대로 둔다
    try:
        if old.exists():
            old.unlink()
    except OSError:
        pass


def add_upload(folder: Path, record: dict) -> None:
    """카페 업로드 기록을 남긴다 (게시판, 글 주소, 올린 파일, 시각)."""
    doc = _read(folder)
    doc.setdefault("version", 1)
    doc.setdefault("uploads", []).append(record)
    _write(folder, doc)


def read_doc(folder: Path) -> dict:
    return _read(folder)


def set_key(folder: Path, key: str, value) -> None:
    """사이드카의 한 항목만 바꿔 저장 (다른 항목은 그대로)."""
    doc = _read(folder)
    doc.setdefault("version", 1)
    doc[key] = value
    _write(folder, doc)


def uploads(folder: Path) -> list[dict]:
    return _read(folder).get("uploads", [])
