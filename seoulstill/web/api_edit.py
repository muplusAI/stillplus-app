"""3단계 보정: 보정 값 저장 · 자동 레벨 · 자동 수평 · 스포이트.

미리보기 그리기(회전 · 커브 · 색)는 화면(JS 캔버스)에서 바로 한다 — 슬라이더를 움직일 때 끊기지 않게.
계산식은 core/imaging.apply_adjust 와 같다. 내보낼 때는 파이썬(Pillow)이 원본 크기로 다시 적용한다.
"""
from __future__ import annotations

import io
import threading

from ..core.curves import PRESETS, apply_dropper, auto_levels
from ..core.imaging import Adjust, crop_ratio, detect_tilt, open_rgb, rotate
from ..i18n import tr

PREVIEW_MAX = 1600


class EditApi:
    _edit_cache: tuple | None = None          # (경로, 수정 시각, PIL 이미지)
    _save_timer: threading.Timer | None = None

    def edit_base(self, i: int):
        p = self.photos[i]
        key = (str(p.path), p.path.stat().st_mtime)
        if not self._edit_cache or self._edit_cache[0] != key:
            im = open_rgb(p.path)
            im.thumbnail((PREVIEW_MAX, PREVIEW_MAX))
            self._edit_cache = (key, im)
        return self._edit_cache[1]

    def preview_bytes(self, i: int) -> bytes:
        im = self.edit_base(i)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=92)   # 흑백(L)도 흑백 JPEG 로
        return buf.getvalue()

    def api_edit_init(self, _):
        return {"presets": [[k, name, pts] for k, (name, pts) in PRESETS.items()],
                "photos": [self._edit_row(i) for i in range(len(self.photos))]}

    def _edit_row(self, i: int) -> dict:
        p = self.photos[i]
        a = p.adjust
        e = a is not None and a.has_effect()
        return {"i": i, "name": p.name, "edited": e, "desc": a.describe() if e else tr("원본"), "ex": p.excluded,
                "v": int(p.mtime.timestamp())}

    def api_edit_photo(self, req):
        i = req["row"]
        p = self.photos[i]
        im = self.edit_base(i)
        ex = p.exif
        info = [f"{i + 1} / {len(self.photos)}"]
        info += [str(x) for x in (ex.get("Model"), ex.get("LensModel")) if x]
        if ex.get("FNumber"):
            info.append(f"f/{ex['FNumber']}")
        if ex.get("ExposureTime"):
            info.append(str(ex["ExposureTime"]))
        return {"row": i, "name": p.name, "info": " · ".join(info), "mono": im.mode == "L",
                "w": im.width, "h": im.height, "adjust": p.adjust.to_dict() if p.adjust else None,
                "v": int(p.path.stat().st_mtime)}

    def api_edit_set(self, req):
        """사진 한 장(또는 여러 장)의 보정 값을 바꾼다. adjust=None 이면 초기화."""
        rows = req.get("rows", [req.get("row")])
        d = req.get("adjust")
        with self.lock:
            for r in rows:
                self.photos[r].adjust = Adjust.from_dict(d) if d else None
            self._schedule_save()
            n = sum(1 for p in self.photos if p.adjust is not None and p.adjust.has_effect())
            return {"rows": [self._edit_row(r) for r in rows], "count": n}

    def _schedule_save(self):
        """끄는 동안 계속 바뀌므로 잠깐 멈췄을 때 한 번만 .stillplus.json 에 저장."""
        if self._save_timer:
            self._save_timer.cancel()
        self._save_timer = threading.Timer(0.8, self.save_adjustments)
        self._save_timer.daemon = True
        self._save_timer.start()

    def api_edit_flush(self, _):
        if self._save_timer:
            self._save_timer.cancel()
            self._save_timer = None
        self.save_adjustments()
        return {}

    def api_edit_auto_level(self, req):
        im = self.edit_base(req["row"])
        curves, text = auto_levels(im, req.get("mode", "rgb"))
        return {"curves": curves, "text": tr("적용: ") + text}

    def api_edit_auto_tilt(self, req):
        im = rotate(self.edit_base(req["row"]), int(req.get("rotate") or 0))
        tilt = detect_tilt(im)
        return {"angle": tilt, "msg": tr("자동 수평: {0:+.1f}°").format(tilt) if tilt else tr("자동 수평: 이미 반듯해요")}

    def api_edit_dropper(self, req):
        sample = tuple(int(x) for x in req["sample"])
        curves = apply_dropper(req["curves"], req["kind"], sample, mono=bool(req.get("mono")))
        return {"curves": curves, "text": tr("스포이트({0}) 값: R{1} G{2} B{3}").format(req["kind"], *sample)}

    def api_edit_crop_info(self, req):
        a = req.get("adjust") or {}
        angle = float(a.get("angle") or 0)
        if not angle:
            return {"text": tr("기울기가 0이면 자르지 않아요.")}
        if not a.get("auto_crop", True):
            return {"text": tr("모서리에 빈 공간(검정)이 생겨요.")}
        im = rotate(self.edit_base(req["row"]), int(a.get("rotate") or 0))
        return {"text": tr("가장자리 약 {0:.0f}% 잘림 · 빈 모서리 없음").format(crop_ratio(im.width, im.height, angle) * 100)}

    def api_edit_describe(self, req):
        a = req.get("adjust")
        return {"text": Adjust.from_dict(a).describe() if a else tr("보정 없음")}
