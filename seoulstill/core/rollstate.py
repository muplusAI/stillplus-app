"""롤 값 · 사진별 값의 처음 상태와 저장 형식, 'EXIF 에 이미 썼는지' 판단.

폴더를 열면: 저장해 둔 값(.stillplus.json 의 roll · frames)이 있으면 그것을, 없으면 사진 EXIF 에서 알 수 있는 만큼만 채운다.
알 수 없는 값은 비워 둔다 — 첫 카메라 · 오늘 날짜처럼 그럴듯한 값을 넣어 두면 틀린 EXIF 를 쓰게 된다.
"""
from __future__ import annotations

import re
from dataclasses import fields
from datetime import date

from .models import FrameInfo, Photo, RollInfo

ROLL_KEYS = ("camera", "lens", "film", "iso", "date", "title", "subject", "rating")
_SKIP = {"memo_in_description"}        # 쓰기 옵션이라 사진별 값으로 저장하지 않음


def to_float(s) -> float | None:
    m = re.search(r"\d+(\.\d+)?", str(s or ""))
    return float(m.group()) if m else None


def _rating(ex: dict) -> int | None:
    r = str(ex.get("Rating", ""))
    return int(r) if r.isdigit() else None


def _common(photos: list[Photo], get):
    """모든 사진에서 같은 값이면 그 값, 하나라도 다르거나 비면 None."""
    vals = {get(p) for p in photos}
    v = vals.pop() if len(vals) == 1 else None
    return v if v not in ("", None) else None


def _text(key):
    return lambda p: str(p.exif.get(key) or "").strip()


def same_model(a, b) -> bool:
    """카메라 · 렌즈 이름이 같은지. 0.5 까지는 제조사를 뺀 'M6' 로 썼으므로 'Leica M6' 와 같은 것으로 본다."""
    a, b = str(a or "").strip().lower(), str(b or "").strip().lower()
    return bool(a and b) and (a == b or a.endswith(" " + b) or b.endswith(" " + a))


def _known(value, items) -> str:
    """EXIF 이름에 맞는 목록의 이름 — 똑같은 이름, 예전 모델 칸, 제조사만 빠진 이름 순서로."""
    for ok in (lambda x: x.name == value, lambda x: x.model == value, lambda x: same_model(value, x.name)):
        hit = next((x.name for x in items if value and ok(x)), "")
        if hit:
            return hit
    return ""


def roll_from_exif(photos: list[Photo], presets) -> dict:
    """사진들의 EXIF 가 모두 같은 값인 항목만 롤 값으로."""
    r = {k: "" for k in ROLL_KEYS}
    r["rating"] = None
    if not photos:
        return r
    model, lens, film = _common(photos, _text("Model")), _common(photos, _text("LensModel")), _common(photos, _text("XPKeywords"))
    r["camera"] = _known(model, presets.cameras)
    r["lens"] = _known(lens, presets.lenses)
    f = next((x for x in presets.films if film and x.name == film), None)
    if f:
        r["film"] = f.name
        iso = _common(photos, _text("ISO"))
        r["iso"] = iso if iso and iso.isdigit() else str(f.iso or "")
    d = _common(photos, lambda p: p.shot_date)
    r["date"] = d.isoformat() if d else ""
    r["title"] = _common(photos, _text("XPTitle")) or ""
    r["subject"] = _common(photos, _text("XPSubject")) or ""
    r["rating"] = _common(photos, lambda p: _rating(p.exif))
    return r


def frame_from_exif(p: Photo, roll: RollInfo) -> FrameInfo:
    """EXIF 에서 읽은 사진별 값. 롤 값과 같은 것은 비워 둔다 (그래야 롤 값을 바꾸면 따라 바뀐다).
    촬영일은 사진별 값으로 넣지 않는다 — 스캐너가 넣은 날짜일 수 있어 롤 촬영일이 먼저다. 롤 촬영일을 비우면 파일의 날짜는 그대로 남는다."""
    ex = p.exif
    fl = to_float(ex.get("FocalLength"))
    if fl and roll.lens and roll.lens.focal_length and abs(fl - roll.lens.focal_length) < 0.05:
        fl = None
    title = str(ex.get("XPTitle") or "").strip()
    rating = _rating(ex)
    return FrameInfo(f_number=to_float(ex.get("FNumber")), exposure_time=str(ex.get("ExposureTime") or "") or None,
                     focal_length=fl, title="" if title == roll.title else title,
                     rating=None if rating == roll.rating else rating)


# ---------------------------------------------------------------- 저장 형식 (바뀐 값만)
def frame_to_dict(f: FrameInfo) -> dict:
    out, base = {}, FrameInfo()
    for x in fields(FrameInfo):
        v = getattr(f, x.name)
        if x.name not in _SKIP and v != getattr(base, x.name):
            out[x.name] = v.isoformat() if isinstance(v, date) else v
    return out


def frame_from_dict(d: dict, base: FrameInfo | None = None) -> FrameInfo:
    """저장한 값 → FrameInfo. base 를 주면 그 위에 덮어쓴다. 모르는 항목 · 깨진 값은 건너뛴다."""
    f = base or FrameInfo()
    names = {x.name for x in fields(FrameInfo)} - _SKIP
    for k, v in d.items():
        if k not in names or v is None:
            continue
        try:
            if k == "shot_date":
                v = date.fromisoformat(str(v))
            elif k in ("f_number", "focal_length", "lat", "lon"):
                v = float(v)
            elif k == "rating":
                v = max(0, min(5, int(v)))
            else:
                v = str(v)
        except (TypeError, ValueError):
            continue
        setattr(f, k, v)
    return f


def clean_roll(r: dict) -> dict:
    out = {k: str(r.get(k) or "") for k in ROLL_KEYS if k != "rating"}
    v = r.get("rating")
    out["rating"] = v if isinstance(v, int) and 0 <= v <= 5 else None
    return out


# ---------------------------------------------------------------- 이미 쓴 EXIF 와 지금 값 비교
CHECK = ("Model", "LensModel", "XPKeywords", "ISO", "DateTimeOriginal", "FNumber", "ExposureTime", "XPTitle", "XPSubject", "Rating")


def _norm(key: str, v) -> str:
    s = str(v if v is not None else "").strip()
    if key == "DateTimeOriginal":
        return s[:16]
    if key in ("FNumber", "ISO", "Rating", "FocalLength"):
        n = to_float(s)
        return f"{n:g}" if n is not None else ""
    if key == "ExposureTime":
        m = re.fullmatch(r"(\d+(?:\.\d+)?)(?:/(\d+(?:\.\d+)?))?\s*(?:s|sec|\")?", s)
        if m and float(m.group(2) or 1):
            return f"{float(m.group(1)) / float(m.group(2) or 1):.4g}"
    return s


def differs(key: str, old, new) -> bool:
    if key in ("Model", "LensModel") and same_model(old, new):
        return False
    return _norm(key, old) != _norm(key, new)


def written_state(exif: dict, tags: dict, presets, known: bool = False) -> str:
    """'' 아직 안 씀 · '✓' 지금 값 그대로 써 있음 · '~' 썼지만 그 뒤 값이 바뀜. known = 이번에 앱이 쓴 사진."""
    if not known:
        model, film = str(exif.get("Model") or ""), str(exif.get("XPKeywords") or "")
        known = bool(model and film) and any(f.name == film for f in presets.films)
    if not known:
        return ""
    return "~" if any(k in tags and differs(k, exif.get(k), tags[k]) for k in CHECK) else "✓"
