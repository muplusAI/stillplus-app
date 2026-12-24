"""사진별 보정(커브·색온도·채도·회전)과 내보내기(리사이즈) — Pillow 사용."""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageEnhance, ImageOps

from .curves import CHANNELS, channel_luts, curve_lut, default_curves, is_linear
from ..i18n import tr


# 보정 구역 (화면의 ① ② ③) 과 거기 든 값
SECTIONS = {"geo": ("rotate", "angle", "flip", "auto_crop"), "tone": ("curves",), "color": ("temperature", "saturation")}


def _clean_auto(d) -> dict:
    out = {}
    try:
        if d and d.get("tilt"):
            out["tilt"] = {"prev": float(d["tilt"].get("prev") or 0)}
        if d and d.get("level"):
            v = d["level"]
            out["level"] = {"mode": "ch" if v.get("mode") == "ch" else "rgb", "text": str(v.get("text") or ""),
                            "prev": {c: [[int(x), int(y)] for x, y in v["prev"][c]] for c in CHANNELS}}
    except (AttributeError, KeyError, TypeError, ValueError):
        pass
    return out


@dataclass
class Adjust:
    """사진 한 장의 보정 값. 원본 파일은 바꾸지 않고 내보낼 때 적용한다."""
    curves: dict = field(default_factory=default_curves)
    temperature: int = 0  # -100 ~ 100 (+ 따뜻하게)
    saturation: int = 0   # -100 ~ 100
    rotate: int = 0       # 0 / 90 / 180 / 270 (시계 방향)
    angle: float = 0.0    # 수평 맞추기 기울기 (도, + 시계 방향), -45 ~ 45
    flip: bool = False    # 좌우 반전
    auto_crop: bool = True  # 기울인 만큼 가장자리 잘라내기 (빈 모서리 없애기)
    # 켜져 있는 자동 보정과 누르기 전 값 — 다시 누르면 돌아간다. {"tilt": {"prev": 각도}, "level": {"mode", "prev": 커브, "text"}}
    # 표시용이라 그리기에는 안 쓴다. 값을 손으로 바꾸거나 다른 사진에 복사하면 뺀다
    auto: dict = field(default_factory=dict)

    def is_identity(self) -> bool:
        return (not self.temperature and not self.saturation and not self.rotate
                and not self.angle and not self.flip
                and all(is_linear(self.curves.get(c, [[0, 0], [255, 255]])) for c in CHANNELS))

    def copy(self) -> "Adjust":
        return copy.deepcopy(self)

    def has_effect(self) -> bool:
        """사진이 실제로 바뀌는지."""
        return not self.is_identity()

    def to_dict(self) -> dict:
        d = {"curves": self.curves, "temperature": self.temperature, "saturation": self.saturation,
             "rotate": self.rotate, "angle": self.angle, "flip": self.flip, "auto_crop": self.auto_crop}
        if self.auto:
            d["auto"] = copy.deepcopy(self.auto)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Adjust":
        curves = default_curves()
        for c in CHANNELS:
            pts = (d.get("curves") or {}).get(c)
            if pts and len(pts) >= 2:
                curves[c] = [[int(x), int(y)] for x, y in pts]
        a = cls(curves=curves, temperature=int(d.get("temperature", 0)),
                saturation=int(d.get("saturation", 0)), rotate=int(d.get("rotate", 0)) % 360,
                angle=float(d.get("angle", 0.0)), flip=bool(d.get("flip", False)),
                auto_crop=bool(d.get("auto_crop", True)), auto=_clean_auto(d.get("auto")))
        # 0.5.0 까지 있던 구역 스위치로 꺼 둔 구역 — 스위치가 없어졌으니 보이던 모습대로 값을 비운다
        for part in d.get("off") or []:
            if part in SECTIONS:
                a.reset(part)
        return a

    def reset(self, part: str) -> None:
        """구역 하나(geo · tone · color)를 원래대로."""
        blank = Adjust()
        for k in SECTIONS[part]:
            setattr(self, k, getattr(blank, k))
        self.auto.pop({"geo": "tilt", "tone": "level"}.get(part), None)

    def describe(self) -> str:
        names = {"rgb": "RGB", "r": "R", "g": "G", "b": "B"}
        parts = [tr('{0} 커브').format(names[c]) for c in CHANNELS if not is_linear(self.curves[c])]
        if self.temperature:
            parts.append(tr('색온도 {0:+d}').format(self.temperature))
        if self.saturation:
            parts.append(tr('채도 {0:+d}').format(self.saturation))
        if self.angle:
            parts.append(tr('수평 {0:+.1f}°').format(self.angle))
        if self.rotate:
            parts.append(tr('회전 {0}°').format(self.rotate))
        if self.flip:
            parts.append(tr("좌우 반전"))
        return " · ".join(parts) or tr("보정 없음")


def open_rgb(path: str | Path) -> Image.Image:
    im = Image.open(path)
    im = ImageOps.exif_transpose(im)
    if im.mode in ("I;16", "I;16B", "I;16L", "I"):
        im = im.point(lambda v: v / 256).convert("L")
    if im.mode not in ("RGB", "L"):
        im = im.convert("RGB")
    return im


def rotate(im: Image.Image, deg: int) -> Image.Image:
    return im.rotate(-deg, expand=True) if deg % 360 else im


def _pixels(im: Image.Image) -> list:
    """픽셀 값 목록 (Pillow 버전에 따라 getdata / get_flattened_data)."""
    f = getattr(im, "get_flattened_data", None)
    return list(f() if f else im.getdata())


def straighten_scale(w: int, h: int, angle: float) -> float:
    """angle 만큼 돌렸을 때 빈 모서리가 안 보이게 하려면 얼마나 확대(=잘라내기)해야 하는지."""
    th = math.radians(abs(angle))
    return math.cos(th) + max(w / h, h / w) * math.sin(th)


def crop_ratio(w: int, h: int, angle: float) -> float:
    """잘려 나가는 면적 비율 (0~1)."""
    s = straighten_scale(w, h, angle)
    return 1 - 1 / (s * s)


def apply_geometry(im: Image.Image, a: Adjust | None) -> Image.Image:
    """90° 회전 → 좌우 반전 → 수평 기울기 → (선택) 빈 모서리 잘라내기."""
    if a is None:
        return im
    im = rotate(im, a.rotate)
    if a.flip:
        im = ImageOps.mirror(im)
    if a.angle:
        w, h = im.size
        fill = 0 if im.mode == "L" else (0, 0, 0)
        im = im.rotate(-a.angle, resample=Image.BICUBIC, expand=False, fillcolor=fill)
        if a.auto_crop:
            s = straighten_scale(w, h, a.angle)
            cw, ch = max(1, int(w / s)), max(1, int(h / s))
            left, top = (w - cw) // 2, (h - ch) // 2
            im = im.crop((left, top, left + cw, top + ch))
    return im


def detect_tilt(im: Image.Image, limit: float = 10.0) -> float:
    """사진 속 긴 수평·수직선(지평선, 건물, 기둥)이 반듯해지는 기울기를 찾는다 (도, + 시계 방향 보정).
    가장자리 성분을 여러 각도로 돌려 보며, 가로·세로 줄 합이 가장 '뾰족'해지는 각도를 고른다.
    (numpy 없이 Pillow만 사용 — 배포 용량을 줄이기 위해)"""
    from PIL import ImageFilter
    g = im.convert("L")
    g.thumbnail((500, 500))
    edges = g.filter(ImageFilter.FIND_EDGES).convert("F")
    w, h = edges.size
    box = (int(w * .15), int(h * .15), int(w * .85), int(h * .85))

    def var(vals) -> float:
        m = sum(vals) / len(vals)
        return sum((v - m) ** 2 for v in vals) / len(vals)

    def score(deg: float) -> float:
        r = edges.rotate(deg, resample=Image.BILINEAR).crop(box)
        rw, rh = r.size
        rows = _pixels(r.resize((1, rh), Image.BOX))   # 줄마다 평균
        cols = _pixels(r.resize((rw, 1), Image.BOX))   # 칸마다 평균
        return var(rows) * rw * rw + var(cols) * rh * rh       # = 줄 합 / 칸 합의 분산

    best = max((x / 2 for x in range(int(-limit * 2), int(limit * 2) + 1)), key=score)
    fine = max((best + x / 10 for x in range(-5, 6)), key=score)
    return round(-fine, 1) + 0.0  # -0.0 방지


def apply_adjust(im: Image.Image, a: Adjust | None) -> Image.Image:
    if a is None:
        return im
    im = apply_geometry(im, a)
    if im.mode == "RGB":
        if not all(is_linear(a.curves[c]) for c in CHANNELS):
            r, g, b = channel_luts(a.curves)
            im = im.point(r + g + b)
        if a.saturation:
            im = ImageEnhance.Color(im).enhance(1 + a.saturation / 100)
        if a.temperature:
            k = a.temperature / 100 * 0.12
            r_lut = [min(255, int(v * (1 + k))) for v in range(256)]
            b_lut = [min(255, int(v * (1 - k))) for v in range(256)]
            im = im.point(r_lut + list(range(256)) + b_lut)
    elif im.mode == "L" and not is_linear(a.curves["rgb"]):
        im = im.point(curve_lut(a.curves["rgb"]))
    return im


@dataclass
class ExportSettings:
    long_edge: int = 1600
    fmt: str = "JPEG"          # JPEG / PNG / TIFF / WEBP
    quality: int = 85
    no_upscale: bool = True
    keep_metadata: bool = True
    suffix: str = "_web"
    adjust: Adjust | None = None

    @property
    def ext(self) -> str:
        return {"JPEG": ".jpg", "PNG": ".png", "TIFF": ".tif", "WEBP": ".webp"}[self.fmt]


def target_size(w: int, h: int, s: ExportSettings) -> tuple[int, int]:
    long_ = max(w, h)
    if s.long_edge <= 0 or (s.no_upscale and long_ <= s.long_edge):
        return w, h
    k = s.long_edge / long_
    return max(1, round(w * k)), max(1, round(h * k))


def export_one(src: str | Path, out_dir: str | Path, s: ExportSettings) -> Path:
    src, out_dir = Path(src), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as orig:
        exif = orig.info.get("exif") if s.keep_metadata else None
        icc = orig.info.get("icc_profile")
    im = apply_adjust(open_rgb(src), s.adjust)
    im = im.resize(target_size(*im.size, s), Image.LANCZOS)
    dst = out_dir / f"{src.stem}{s.suffix}{s.ext}"
    kw: dict = {}
    if s.fmt in ("JPEG", "WEBP"):
        kw["quality"] = s.quality
    if exif:
        kw["exif"] = exif
    if icc:
        kw["icc_profile"] = icc
    im.save(dst, s.fmt, **kw)
    return dst
