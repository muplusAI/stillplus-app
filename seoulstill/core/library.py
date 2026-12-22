"""스캔 폴더 읽기."""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from .models import Photo

SUPPORTED_EXT = {".jpg", ".jpeg", ".tif", ".tiff", ".png", ".webp"}


def natural_key(s: str):
    """SCAN_2 가 SCAN_10 보다 앞에 오도록 숫자를 숫자로 비교."""
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", s)]


def scan_folder(folder: str | Path, recursive: bool = False) -> list[Photo]:
    folder = Path(folder)
    if not folder.is_dir():
        raise NotADirectoryError(folder)
    it = folder.rglob("*") if recursive else folder.iterdir()
    photos: list[Photo] = []
    for p in it:
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXT and not p.name.startswith("."):
            st = p.stat()
            photos.append(Photo(path=p, size_bytes=st.st_size, mtime=datetime.fromtimestamp(st.st_mtime)))
    photos.sort(key=lambda ph: natural_key(str(ph.path.relative_to(folder))))
    return photos


def human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"
