"""장비 프리셋 저장/불러오기 (사용자 설정 폴더의 presets.json).

카메라 · 렌즈 · 필름 · 조합(키트) 네 종류. 파일을 손으로 고치거나 예전 버전 파일이어도
모르는 항목은 무시하고 읽는다.
"""
from __future__ import annotations

import copy
import json
import os
import sys
from dataclasses import asdict, fields
from pathlib import Path

from .. import paths as _paths

from .models import CameraPreset, FilmPreset, KitPreset, LensPreset

KINDS = {"cameras": CameraPreset, "lenses": LensPreset, "films": FilmPreset, "kits": KitPreset}

DEFAULT = {
    "cameras": [
        {"name": "Nikon FM2", "make": "Nikon", "model": "FM2", "mount": "Nikon F", "format": "135"},
        {"name": "Canon AE-1 Program", "make": "Canon", "model": "AE-1 Program", "mount": "Canon FD", "format": "135"},
        {"name": "Leica M6", "make": "Leica", "model": "M6", "mount": "Leica M", "format": "135"},
        {"name": "Contax T2", "make": "Contax", "model": "T2", "format": "135", "fixed_lens": "Sonnar 38mm f/2.8 (T2)"},
        {"name": "Mamiya RB67", "make": "Mamiya", "model": "RB67 Pro S", "mount": "Mamiya RB", "format": "67"},
    ],
    "lenses": [
        {"name": "Nikkor 50mm f/1.4 AI-S", "make": "Nikon", "model": "Nikkor 50mm f/1.4 AI-S", "focal_length": 50, "max_aperture": 1.4, "mount": "Nikon F"},
        {"name": "Nikkor 28mm f/2.8 AI-S", "make": "Nikon", "model": "Nikkor 28mm f/2.8 AI-S", "focal_length": 28, "max_aperture": 2.8, "mount": "Nikon F"},
        {"name": "Canon FD 50mm f/1.8", "make": "Canon", "model": "FD 50mm f/1.8", "focal_length": 50, "max_aperture": 1.8, "mount": "Canon FD"},
        {"name": "Summicron-M 35mm f/2", "make": "Leica", "model": "Summicron-M 35mm f/2", "focal_length": 35, "max_aperture": 2.0, "mount": "Leica M"},
        {"name": "Sonnar 38mm f/2.8 (T2)", "make": "Carl Zeiss", "model": "Sonnar T* 38mm f/2.8", "focal_length": 38, "max_aperture": 2.8},
        {"name": "Sekor C 127mm f/3.8", "make": "Mamiya", "model": "Sekor C 127mm f/3.8", "focal_length": 127, "max_aperture": 3.8, "mount": "Mamiya RB"},
    ],
    "films": [
        {"name": "Kodak Ektar 100", "iso": 100, "make": "Kodak", "kind": "color_neg"},
        {"name": "Kodak Portra 400", "iso": 400, "make": "Kodak", "kind": "color_neg"},
        {"name": "Kodak Gold 200", "iso": 200, "make": "Kodak", "kind": "color_neg"},
        {"name": "Fujifilm Velvia 50", "iso": 50, "make": "Fujifilm", "kind": "slide"},
        {"name": "Ilford HP5 Plus", "iso": 400, "make": "Ilford", "kind": "bw"},
        {"name": "Kodak Tri-X 400", "iso": 400, "make": "Kodak", "kind": "bw"},
    ],
    "kits": [],
}


def config_dir() -> Path:
    """사용자 설정 폴더 (…/StillPlus, 예전 폴더 이전은 paths.config_dir)."""
    return _paths.config_dir()


def _build(cls, d: dict):
    names = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in d.items() if k in names})


def parse(data: dict) -> dict[str, list]:
    out = {}
    for key, cls in KINDS.items():
        items = []
        for d in data.get(key, []) or []:
            if isinstance(d, dict) and d.get("name"):
                try:
                    items.append(_build(cls, d))
                except (TypeError, ValueError):
                    pass
        out[key] = items
    return out


class PresetStore:
    def __init__(self, path: Path | None = None):
        self.path = path or (config_dir() / "presets.json")
        data = DEFAULT
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = DEFAULT
        self._set(parse(data))

    def _set(self, parsed: dict[str, list]) -> None:
        self.cameras: list[CameraPreset] = parsed["cameras"]
        self.lenses: list[LensPreset] = parsed["lenses"]
        self.films: list[FilmPreset] = parsed["films"]
        self.kits: list[KitPreset] = parsed["kits"]

    def to_dict(self) -> dict:
        return {k: [asdict(x) for x in getattr(self, k)] for k in KINDS}

    def snapshot(self) -> dict:
        return copy.deepcopy(self.to_dict())

    def restore(self, snap: dict) -> None:
        self._set(parse(snap))

    def save(self) -> None:
        self.path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    # ------------------------------------------------------------ 찾기
    def camera(self, name: str) -> CameraPreset | None:
        return next((c for c in self.cameras if c.name == name), None)

    def lens(self, name: str) -> LensPreset | None:
        return next((l for l in self.lenses if l.name == name), None)

    def film(self, name: str) -> FilmPreset | None:
        return next((f for f in self.films if f.name == name), None)

    def lenses_for(self, camera: CameraPreset | None) -> list[LensPreset]:
        """카메라 마운트에 맞는 렌즈. 마운트가 비어 있는 렌즈/카메라는 어디든 허용."""
        # 다른 카메라의 일체형 렌즈는 빼고
        fixed = {c.fixed_lens for c in self.cameras if c.fixed_lens and c is not camera}
        lenses = [l for l in self.lenses if l.name not in fixed]
        if camera is None or not camera.mount:
            return lenses
        return [l for l in lenses if not l.mount or l.mount == camera.mount]

    def mounts(self) -> list[str]:
        return sorted({x.mount for x in self.cameras + self.lenses if x.mount})

    def unique_name(self, kind: str, base: str) -> str:
        names = {x.name for x in getattr(self, kind)}
        if base not in names:
            return base
        i = 2
        while f"{base} ({i})" in names:
            i += 1
        return f"{base} ({i})"

    # ------------------------------------------------------------ 가져오기 / 내보내기
    def export_to(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    def import_from(self, path: str | Path) -> dict[str, int]:
        """다른 파일의 프리셋을 합친다. 같은 이름은 건너뜀. 종류별 추가 개수 반환."""
        incoming = parse(json.loads(Path(path).read_text(encoding="utf-8")))
        added = {}
        for kind, items in incoming.items():
            mine = getattr(self, kind)
            names = {x.name for x in mine}
            new = [x for x in items if x.name not in names]
            mine.extend(new)
            added[kind] = len(new)
        return added
