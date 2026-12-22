"""톤 커브 · 자동 레벨 · 스포이트(검정/회색/흰점).

커브는 채널별 점 목록 [[입력, 출력], ...] (0~255)으로 저장한다.
채널: "rgb"(전체), "r", "g", "b". 적용 순서는 채널 커브 → RGB 커브 (포토샵과 같음).
"""
from __future__ import annotations

import copy
import math
from ..i18n import tr

CHANNELS = ("rgb", "r", "g", "b")
LINEAR = [[0, 0], [255, 255]]

PRESETS: dict[str, tuple[str, list[list[int]]]] = {
    "linear": (tr("기본 (직선)"), LINEAR),
    "s1": (tr("약한 대비 (S)"), [[0, 0], [64, 54], [192, 202], [255, 255]]),
    "s2": (tr("강한 대비 (S)"), [[0, 0], [64, 40], [192, 216], [255, 255]]),
    "bright": (tr("밝게"), [[0, 0], [128, 156], [255, 255]]),
    "dark": (tr("어둡게"), [[0, 0], [128, 104], [255, 255]]),
    "fade": (tr("필름 페이드"), [[0, 28], [128, 132], [255, 245]]),
}


def default_curves() -> dict[str, list[list[int]]]:
    return {c: copy.deepcopy(LINEAR) for c in CHANNELS}


def is_linear(points) -> bool:
    return [list(p) for p in points] == LINEAR


def _clamp(v, lo=0, hi=255):
    return max(lo, min(hi, v))


def curve_lut(points) -> list[int]:
    """점들을 단조 3차 보간(Fritsch–Carlson)으로 이어 256칸 LUT를 만든다.
    점 사이가 출렁이거나 넘치지 않아 포토샵 커브와 비슷하게 동작한다."""
    p = sorted((int(x), int(y)) for x, y in points)
    if len(p) < 2:
        return list(range(256))
    xs, ys = [q[0] for q in p], [q[1] for q in p]
    n = len(p)
    d = [(ys[i + 1] - ys[i]) / ((xs[i + 1] - xs[i]) or 1) for i in range(n - 1)]
    m = [0.0] * n
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, n - 1):
        m[i] = 0.0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2
    for i in range(n - 1):
        if d[i] == 0:
            m[i] = m[i + 1] = 0.0
            continue
        a, b = m[i] / d[i], m[i + 1] / d[i]
        s = a * a + b * b
        if s > 9:
            t = 3 / math.sqrt(s)
            m[i], m[i + 1] = t * a * d[i], t * b * d[i]
    lut = []
    seg = 0
    for x in range(256):
        if x <= xs[0]:
            v = ys[0]
        elif x >= xs[-1]:
            v = ys[-1]
        else:
            while x > xs[seg + 1]:
                seg += 1
            h = xs[seg + 1] - xs[seg]
            t = (x - xs[seg]) / h
            t2, t3 = t * t, t * t * t
            v = ((2 * t3 - 3 * t2 + 1) * ys[seg] + (t3 - 2 * t2 + t) * h * m[seg]
                 + (-2 * t3 + 3 * t2) * ys[seg + 1] + (t3 - t2) * h * m[seg + 1])
        lut.append(int(round(_clamp(v))))
    return lut


def channel_luts(curves: dict) -> tuple[list[int], list[int], list[int]]:
    """채널 커브 → RGB 커브 순서로 합성한 R, G, B LUT."""
    master = curve_lut(curves.get("rgb", LINEAR))
    out = []
    for c in ("r", "g", "b"):
        ch = curve_lut(curves.get(c, LINEAR))
        out.append([master[ch[v]] for v in range(256)])
    return out[0], out[1], out[2]


# ---------------------------------------------------------------- 자동 레벨
def clip_range(hist: list[int], clip: float = 0.005) -> tuple[int, int]:
    """히스토그램 양 끝에서 clip 비율만큼 잘라낸 (검정, 흰색) 입력값."""
    total = sum(hist)
    if total == 0:
        return 0, 255
    limit = total * clip
    acc, lo = 0, 0
    for i, v in enumerate(hist):
        acc += v
        if acc > limit:
            lo = i
            break
    acc, hi = 0, 255
    for i in range(255, -1, -1):
        acc += hist[i]
        if acc > limit:
            hi = i
            break
    if hi - lo < 10:
        return 0, 255
    return lo, hi


def auto_levels(im, mode: str = "rgb", clip: float = 0.005) -> tuple[dict, str]:
    """PIL 이미지에서 자동 레벨 커브를 계산. (커브, 설명) 반환.
    mode="rgb": 밝기 기준 한 번에 / mode="ch": 채널별(색 틀어짐까지 보정)."""
    curves = default_curves()
    if mode == "rgb" or im.mode != "RGB":
        lo, hi = clip_range(im.convert("L").histogram(), clip)
        curves["rgb"] = [[lo, 0], [hi, 255]]
        return curves, tr('검정 {0} → 0 · 흰색 {1} → 255').format(lo, hi)
    h = im.histogram()
    parts = []
    for i, c in enumerate("rgb"):
        lo, hi = clip_range(h[i * 256:(i + 1) * 256], clip)
        curves[c] = [[lo, 0], [hi, 255]]
        parts.append(f"{c.upper()} {lo}–{hi}")
    return curves, " · ".join(parts)


# ---------------------------------------------------------------- 스포이트
def _set_end(points, v, end: str):
    pts = sorted([list(p) for p in points])
    if end == "black":
        pts[0] = [min(int(v), pts[1][0] - 2), 0]
    else:
        pts[-1] = [max(int(v), pts[-2][0] + 2), 255]
    return pts


def _set_mid(points, v, target):
    pts = sorted([list(p) for p in points])
    if not (pts[0][0] + 3 < v < pts[-1][0] - 3):
        return pts
    pts = [p for i, p in enumerate(pts) if i in (0, len(pts) - 1) or abs(p[0] - v) >= 8]
    pts.append([int(v), int(target)])
    return sorted(pts)


def apply_dropper(curves: dict, kind: str, sample: tuple[int, int, int], mono: bool = False) -> dict:
    """kind: black / gray / white. sample: 보정 전 사진에서 찍은 (R,G,B)."""
    curves = copy.deepcopy(curves)
    if mono:
        v = sum(sample) / 3
        if kind in ("black", "white"):
            curves["rgb"] = _set_end(curves["rgb"], v, kind)
        return curves
    if kind in ("black", "white"):
        for c, v in zip("rgb", sample):
            curves[c] = _set_end(curves[c], v, kind)
    elif kind == "gray":
        target = round(sum(sample) / 3)
        for c, v in zip("rgb", sample):
            curves[c] = _set_mid(curves[c], v, target)
    return curves
