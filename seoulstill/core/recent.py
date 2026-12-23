"""최근 연 폴더 — 홈 화면의 '최근 폴더' 카드 · 목록.

설정 폴더의 recent.json 에 최근 것부터 12개까지 둔다.
항목: path · name · count(사진 수) · size · camera · lens · film · when(마지막 작업, ISO 분 단위) · thumbs(작은 JPEG data URL 최대 3장)
썸네일은 폴더를 열 때 한 번 만들어 같이 저장한다 (폴더가 없어져도 카드는 보이게).
"""
from __future__ import annotations

import base64
import io
import json
from datetime import datetime
from pathlib import Path

from .models import is_scanner
from .presets import config_dir

MAX = 12
FILE = "recent.json"


def _path() -> Path:
    return config_dir() / FILE


def _same(a, b) -> bool:
    return str(a).lower() == str(b).lower()


def load() -> list[dict]:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - 없거나 깨졌으면 빈 목록
        return []
    return [d for d in data if isinstance(d, dict) and d.get("path")] if isinstance(data, list) else []


def save(items: list[dict]) -> None:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(items[:MAX], ensure_ascii=False), encoding="utf-8")


def thumb_data_url(path: Path, w: int = 240) -> str:
    from PIL import Image, ImageOps
    with Image.open(path) as im:
        im.draft("RGB", (w * 2, w * 2))
        im = ImageOps.exif_transpose(im)
        if im.mode in ("I;16", "I;16B", "I;16L", "I"):
            im = im.point(lambda v: v / 256).convert("L")
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        im.thumbnail((w, w))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=72)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def summary_from_exif(photos) -> dict:
    """사진 EXIF 에서 카메라 · 렌즈 · 필름 요약 (앱이 쓴 EXIF 라면 필름은 XPKeywords 에 있다)."""
    for p in photos:
        ex = getattr(p, "exif", None) or {}
        cam = "" if is_scanner(ex) else str(ex.get("Model") or "").strip()
        lens = str(ex.get("LensModel") or "").strip()
        film = str(ex.get("XPKeywords") or "").strip() or str(ex.get("UserComment") or "").split(" @")[0].strip()
        if cam or lens or film:
            return {"camera": cam, "lens": lens, "film": film}
    return {"camera": "", "lens": "", "film": ""}


def record(folder, photos, size_text: str = "", summary: dict | None = None, thumbs: bool = True) -> dict:
    """폴더를 열었을 때: 맨 앞에 넣거나 올린다."""
    folder = Path(folder)
    items = load()
    old = next((d for d in items if _same(d.get("path"), folder)), {})
    items = [d for d in items if not _same(d.get("path"), folder)]
    entry = {**old, "path": str(folder), "name": folder.name, "count": len(photos), "size": size_text,
             "when": datetime.now().isoformat(timespec="minutes")}
    s = summary or summary_from_exif(photos)
    for k in ("camera", "lens", "film"):
        entry[k] = s.get(k) or old.get(k, "")
    if thumbs:
        pics = []
        for p in ([p for p in photos if not getattr(p, "excluded", False)] or list(photos))[:3]:
            try:
                pics.append(thumb_data_url(p.path))
            except Exception:  # noqa: BLE001 - 썸네일이 안 되면 빈 칸
                pass
        if pics:
            entry["thumbs"] = pics
    items.insert(0, entry)
    save(items)
    return entry


def update(folder, **fields) -> None:
    """EXIF 를 쓴 뒤 카메라 · 렌즈 · 필름 · 마지막 작업일 갱신 (순서는 그대로)."""
    items = load()
    for d in items:
        if _same(d.get("path"), folder):
            d.update({k: v for k, v in fields.items() if v})
            d["when"] = datetime.now().isoformat(timespec="minutes")
            save(items)
            return


def remove(path) -> None:
    save([d for d in load() if not _same(d.get("path"), path)])


def listing() -> list[dict]:
    items = load()
    for d in items:
        d["missing"] = not Path(d["path"]).is_dir()
    return items
