"""Still+ 데이터 모델.

UI(Qt)에 의존하지 않는 순수 파이썬 객체만 둔다. 테스트와 재사용을 쉽게 하기 위함.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from datetime import date, datetime
from pathlib import Path
from ..i18n import tr


# 스캐너가 EXIF 카메라 칸에 자기 이름을 넣는 경우 (현상소 Noritsu · Frontier, 가정용 스캐너)
_SCANNER = re.compile(r"noritsu|ez controller|\bsp-?(500|1500|2000|2500|3000)\b|frontier|pakon|epson(?!.*r-d1)|plustek|reflecta|pacific image|"
                      r"primefilm|opticfilm|coolscan|super coolscan|\bls-?\d{2,4}\b|imacon|flextight|canoscan|scanjet|perfection v", re.I)


def is_scanner(exif: dict) -> bool:
    return bool(_SCANNER.search(f"{exif.get('Make') or ''} {exif.get('Model') or ''}"))


# ---------------------------------------------------------------- 사진 한 장
@dataclass
class Photo:
    path: Path
    size_bytes: int
    mtime: datetime
    exif: dict = field(default_factory=dict)  # ExifTool 태그명 -> 값
    adjust: object = None                     # imaging.Adjust (사진별 보정, 없으면 None)
    excluded: bool = False                    # 1단계에서 '제외'로 표시 → 이후 단계 작업 대상에서 빠짐
    own_date: date | None = None              # 1단계에서 이 사진에 따로 넣은 촬영일 (web/base.sync_photos 가 채움)
    own_title: str = ""                       # 1단계에서 이 사진에 따로 넣은 제목

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def stem(self) -> str:
        return self.path.stem

    @property
    def shot_date(self) -> date | None:
        """EXIF DateTimeOriginal(촬영일). 필름 스캔은 보통 비어 있다."""
        raw = self.exif.get("DateTimeOriginal")
        if not raw:
            return None
        try:
            return datetime.strptime(str(raw)[:10], "%Y:%m:%d").date()
        except ValueError:
            return None

    @property
    def has_camera_info(self) -> bool:
        return bool(self.exif.get("Make") or self.exif.get("Model")) and not is_scanner(self.exif)


# ---------------------------------------------------------------- 장비 프리셋
# 필름 포맷 → 35mm 환산 배율 (FocalLengthIn35mmFormat 계산용)
FORMATS: dict[str, tuple[str, float]] = {
    "135": ("35mm (135)", 1.0),
    "half": (tr("하프 프레임"), 1.41),
    "645": (tr("중형 6×4.5"), 0.62),
    "66": (tr("중형 6×6"), 0.55),
    "67": (tr("중형 6×7"), 0.48),
    "69": (tr("중형 6×9"), 0.43),
    "4x5": (tr("대형 4×5"), 0.27),
}

@dataclass
class CameraPreset:
    name: str
    make: str = ""
    model: str = ""          # 0.5 까지 쓰던 칸. 이제 EXIF 에는 name 을 쓰고, 예전에 쓴 사진을 알아볼 때만 본다
    mount: str = ""          # 예: Nikon F, Canon FD, Leica M. 같은 마운트 렌즈만 보여 줄 때 사용
    format: str = "135"      # FORMATS 키
    serial: str = ""         # BodySerialNumber
    fixed_lens: str = ""     # 0.5 까지의 '렌즈 일체형' — 화면에서는 뺌. 이 카메라를 고르면 처음에 넣어 줄 렌즈로만 쓴다


@dataclass
class LensPreset:
    name: str
    make: str = ""
    model: str = ""          # 0.5 까지 쓰던 칸. 이제 EXIF 에는 name 을 쓰고, 예전에 쓴 사진을 알아볼 때만 본다
    focal_length: float | None = None   # mm (줌이면 가장 짧은 쪽)
    focal_max: float | None = None      # 줌 렌즈의 가장 긴 쪽 (단렌즈면 비움)
    max_aperture: float | None = None   # f값
    mount: str = ""
    serial: str = ""

    @property
    def is_zoom(self) -> bool:
        return bool(self.focal_max and self.focal_length and self.focal_max > self.focal_length)


@dataclass
class FilmPreset:
    name: str
    iso: int | None = None        # 박스 감도 (비울 수 있음)
    make: str = ""
    kind: str = ""           # 0.5 까지의 필름 종류 — 쓰는 곳이 없어 화면에서 뺌 (파일 값만 보존)


@dataclass
class KitPreset:
    """자주 쓰는 조합 (카메라 + 렌즈 + 필름 + 작가)."""
    name: str
    camera: str = ""
    lens: str = ""
    film: str = ""
    artist: str = ""
    iso: int | None = None  # 증감 현상 조합이면 노출 ISO (예: HP5 @1600)


# ---------------------------------------------------------------- 롤(필름 한 통)
@dataclass
class RollInfo:
    camera: CameraPreset | None = None
    lens: LensPreset | None = None
    film: FilmPreset | None = None
    exposure_iso: int | None = None  # 증감 현상 시 실제로 노출한 감도 (예: HP5 @1600)
    start: date | None = None
    end: date | None = None
    place: str = ""
    artist: str = ""
    title: str = ""            # 제목 (사진별 제목이 없을 때)
    subject: str = ""          # 주제
    rating: int | None = None  # 등급 0~5 (None = 건드리지 않음)


# Windows 탐색기 '등급' 별 수 → RatingPercent
RATING_PERCENT = {0: 0, 1: 1, 2: 25, 3: 50, 4: 75, 5: 99}


def push_pull_text(box_iso: int | None, exposure_iso: int | None) -> str:
    """400 → 1600 이면 'push +2'."""
    import math
    if not box_iso or not exposure_iso or exposure_iso == box_iso:
        return ""
    stops = math.log2(exposure_iso / box_iso)
    sign = "push +" if stops > 0 else "pull -"
    return f"{sign}{round(abs(stops), 1):g}"


@dataclass
class FrameInfo:
    """프레임(사진 한 장)별로 롤 정보와 다르게 줄 값."""
    shot_date: date | None = None
    f_number: float | None = None
    exposure_time: str | None = None  # "1/250"
    focal_length: float | None = None
    memo: str = ""
    time: str = ""                 # "10:12" — 촬영 메모에서 온 시각 (없으면 정오)
    place: str = ""                # 컷별 위치 이름 (없으면 롤의 촬영지)
    lat: float | None = None
    lon: float | None = None
    memo_in_description: bool = True  # 컷 메모를 주석(설명)에도 붙이기
    title: str = ""                # 사진별 제목 (비우면 롤의 제목)
    rating: int | None = None      # 사진별 등급 (None = 롤의 등급)


def roll_to_tags(roll: RollInfo, frame: FrameInfo | None = None) -> dict[str, object]:
    """롤/프레임 정보를 ExifTool 태그 딕셔너리로 바꾼다. 빈 값은 넣지 않는다."""
    t: dict[str, object] = {}
    cam, lens, film = roll.camera, roll.lens, roll.film
    if cam:
        if cam.make:
            t["Make"] = cam.make
        t["Model"] = cam.name
        if cam.serial:
            t["BodySerialNumber"] = cam.serial
    if lens:
        if lens.make:
            t["LensMake"] = lens.make
        t["LensModel"] = lens.name
        if lens.serial:
            t["LensSerialNumber"] = lens.serial
        if lens.focal_length:
            fmax = lens.focal_max or lens.focal_length
            ap = lens.max_aperture or 0
            t["LensInfo"] = f"{lens.focal_length:g} {fmax:g} {ap:g} {ap:g}" if ap else f"{lens.focal_length:g} {fmax:g} 0 0"
            if not lens.is_zoom:
                t["FocalLength"] = lens.focal_length
        if lens.max_aperture:
            t["MaxApertureValue"] = lens.max_aperture
    if not film and roll.exposure_iso:
        t["ISO"] = roll.exposure_iso          # 필름을 안 골라도 넣은 ISO 는 쓴다
    if film:
        iso = roll.exposure_iso or film.iso
        if iso:
            t["ISO"] = iso
        pp = push_pull_text(film.iso, roll.exposure_iso)
        desc = film.name + (f" @{iso} ({pp})" if pp else "")
        # 필름 정보는 제목 · 주제가 아니라 주석과 태그로 (Windows 탐색기: 주석 · 태그)
        t["UserComment"] = t["XPComment"] = desc
        t["XPKeywords"] = t["XMP-dc:Subject"] = film.name
    if roll.artist:
        t["Artist"] = roll.artist
        t["Copyright"] = roll.artist
    if roll.place:
        t["XMP-photoshop:City"] = roll.place

    shot = (frame.shot_date if frame else None) or roll.start
    if shot:
        hhmm = (frame.time if frame and frame.time else "12:00")
        stamp = shot.strftime("%Y:%m:%d ") + (hhmm + ":00" if hhmm.count(":") == 1 else hhmm)
        t["DateTimeOriginal"] = stamp
        t["CreateDate"] = stamp
    if frame:
        if frame.f_number:
            t["FNumber"] = frame.f_number
        if frame.exposure_time:
            t["ExposureTime"] = frame.exposure_time
        if frame.focal_length:
            t["FocalLength"] = frame.focal_length
        if frame.memo and frame.memo_in_description:
            base = t.get("UserComment", "")
            t["UserComment"] = t["XPComment"] = f"{base} · {frame.memo}" if base else frame.memo
        if frame.place:
            t["XMP-photoshop:City"] = frame.place
        if frame.lat is not None and frame.lon is not None:
            t["GPSLatitude"], t["GPSLatitudeRef"] = abs(frame.lat), "N" if frame.lat >= 0 else "S"
            t["GPSLongitude"], t["GPSLongitudeRef"] = abs(frame.lon), "E" if frame.lon >= 0 else "W"
    # 제목 · 주제 · 등급
    title = (frame.title if frame and frame.title else "") or roll.title
    if title or frame is not None:
        # EXIF 쓰기(frame 있음)에서는 빈 값도 써서, 예전 버전이 제목에 넣었던 필름 이름을 지운다
        t["ImageDescription"] = t["XMP-dc:Title"] = t["XPTitle"] = title
    if roll.subject or frame is not None:
        t["XPSubject"] = t["XMP-dc:Description"] = roll.subject
    rating = frame.rating if frame and frame.rating is not None else roll.rating
    if rating is not None:
        r = max(0, min(5, int(rating)))
        t["Rating"] = t["XMP-xmp:Rating"] = r
        t["RatingPercent"] = RATING_PERCENT[r]
    fl = t.get("FocalLength")
    if fl and cam and cam.format in FORMATS:
        t["FocalLengthIn35mmFormat"] = round(float(fl) / FORMATS[cam.format][1])
    return t


def tag_text(key: str, value) -> str:
    """화면에 보여 줄 태그 값. LensInfo 는 규격이 네 숫자(최소 · 최대 초점거리, 각각의 최대 개방)라 '50mm f/1.4' 로 풀어 보인다."""
    if key != "LensInfo":
        return str(value)
    a, b, fa, fb = (str(value).split() + ["0"] * 4)[:4]
    f = "" if fa == "0" else f" f/{fa}" + ("" if fb in (fa, "0") else f"-{fb}")
    return a + ("" if b == a else f"-{b}") + "mm" + f


def to_dict(obj) -> dict:
    return asdict(obj)
