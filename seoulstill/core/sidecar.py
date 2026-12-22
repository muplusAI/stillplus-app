"""사진별 보정 값을 사진 폴더의 .stillplus.json 에 저장 (원본 파일은 건드리지 않음).

예전 이름(SeoulStill 시절)의 사이드카만 있는 폴더도 그대로 읽고, 저장할 때 새 이름으로 옮긴다
(새 파일 쓰기가 성공한 뒤에만 예전 파일을 지움)."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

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


def load_into(photos: list[Photo]) -> int:
    """각 사진 폴더의 사이드카를 읽어 photo.adjust 에 채운다. 불러온 장수 반환."""
    cache: dict[Path, dict] = {}
    n = 0
    for p in photos:
        folder = p.path.parent
        if folder not in cache:
            cache[folder] = _read(folder).get("adjust", {})
        d = cache[folder].get(p.name)
        if d:
            p.adjust = Adjust.from_dict(d)
            n += 1
    return n


def save(photos: list[Photo]) -> None:
    """사진이 있는 폴더마다 보정된 사진만 기록한다. 보정이 하나도 없으면 파일을 지운다."""
    by_folder: dict[Path, dict] = defaultdict(dict)
    folders = set()
    for p in photos:
        folders.add(p.path.parent)
        if p.adjust is not None and not p.adjust.is_identity():
            by_folder[p.path.parent][p.name] = p.adjust.to_dict()
    for folder in folders:
        doc = _read(folder)
        doc["version"] = 1
        doc["adjust"] = by_folder.get(folder, {})
        _write(folder, doc)


def _read(folder: Path) -> dict:
    f = path_of(folder)
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except (OSError, ValueError):
        return {}


def _write(folder: Path, doc: dict) -> None:
    """새 이름으로 쓰고, 성공하면 예전 이름 파일을 지운다.
    보정 값도 업로드 기록도 작업 기록도 없으면 파일을 지운다 (예전 이름 파일도)."""
    folder = Path(folder)
    new, old = folder / FILENAME, folder / LEGACY_FILENAME   # legacy
    try:
        if doc.get("adjust") or doc.get("uploads") or doc.get("history"):
            new.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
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
