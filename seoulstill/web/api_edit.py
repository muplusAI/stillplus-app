"""3단계 보정: 보정 값 저장 · 자동 레벨 · 자동 수평 · 스포이트.

미리보기 그리기(회전 · 커브 · 색)는 화면(JS 캔버스)에서 바로 한다 — 슬라이더를 움직일 때 끊기지 않게.
계산식은 core/imaging.apply_adjust 와 같다. 내보낼 때는 파이썬(Pillow)이 원본 크기로 다시 적용한다.
"""
from __future__ import annotations

import copy
import io

from ..core.curves import PRESETS, apply_dropper, auto_levels
from ..core.imaging import SECTIONS, Adjust, apply_adjust, crop_ratio, detect_tilt, open_rgb, rotate
from ..i18n import tr

PREVIEW_MAX = 1600


class EditApi:
    _edit_cache: tuple | None = None          # (경로, 수정 시각, PIL 이미지)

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
            self.schedule_save()
            n = sum(1 for p in self.photos if p.adjust is not None and p.adjust.has_effect())
            return {"rows": [self._edit_row(r) for r in rows], "count": n}

    def api_edit_flush(self, _):
        if self._save_timer:
            self._save_timer.cancel()
            self._save_timer = None
        self.save_adjustments()
        return {}

    # ------------------------------------------------------------ 여러 장에 한 번에
    def _snapshot(self, rows) -> list:
        """되돌리기용 — [[번호, 지금 보정 값(없으면 None)], ...]"""
        return [[r, self.photos[r].adjust.to_dict() if self.photos[r].adjust else None] for r in rows]

    def api_edit_apply(self, req):
        """한 사진의 보정 값을 여러 장에. parts 에 든 구역(geo · tone · color)만 바꾸고 나머지 값은 그대로 둔다."""
        src = Adjust.from_dict(req.get("adjust") or {})
        parts = [x for x in req.get("parts") or [] if x in SECTIONS]
        with self.lock:
            rows = [r for r in req.get("rows") or [] if 0 <= r < len(self.photos)]
            undo = self._snapshot(rows)
            for r in rows:
                a = self.photos[r].adjust.copy() if self.photos[r].adjust else Adjust()
                for part in parts:
                    a.reset(part)
                    for k in SECTIONS[part]:
                        setattr(a, k, copy.deepcopy(getattr(src, k)))
                self.photos[r].adjust = None if a.is_identity() else a
            self.schedule_save()
            return {"rows": [self._edit_row(r) for r in rows], "undo": undo}

    def api_edit_auto_all(self, req):
        """사진마다 자동 레벨을 따로 계산해 넣는다 (뒤에서 실행, 화면은 job 으로 확인)."""
        mode = req.get("mode", "rgb")
        rows = [r for r in req.get("rows") or [] if 0 <= r < len(self.photos)]
        photos, load = self.photos, self.load_count

        def work(job):
            undo, errors = [], []
            for n, r in enumerate(rows):
                if job.cancel or self.load_count != load:
                    break
                p = photos[r]
                job.progress(tr("자동 레벨 {0} / {1}").format(n + 1, len(rows)), n)
                try:
                    im = open_rgb(p.path)
                    im.thumbnail((PREVIEW_MAX, PREVIEW_MAX))
                    curves, text = auto_levels(im, mode)
                except Exception as e:  # noqa: BLE001 - 못 여는 사진은 건너뛰고 알려 줌
                    errors.append(f"{p.name}: {e}")
                    continue
                with self.lock:
                    undo.append([r, p.adjust.to_dict() if p.adjust else None])
                    a = p.adjust.copy() if p.adjust else Adjust()
                    before = a.auto.get("level", {}).get("prev") or a.curves     # 이미 자동이면 그 전의 값
                    a.curves, a.auto["level"] = curves, {"mode": mode, "prev": before, "text": text}
                    p.adjust = None if a.is_identity() else a
            if self.load_count != load:
                return {"rows": [], "undo": [], "errors": []}
            with self.lock:
                self.schedule_save()
                return {"rows": [self._edit_row(r) for r, _a in undo], "undo": undo, "errors": errors[:5]}

        self.start_job("auto_all", work, total=len(rows))
        return {"total": len(rows)}

    def api_edit_restore(self, req):
        with self.lock:
            rows = []
            for r, d in req.get("items") or []:
                if 0 <= r < len(self.photos):
                    self.photos[r].adjust = Adjust.from_dict(d) if d else None
                    rows.append(r)
            self.schedule_save()
            return {"rows": [self._edit_row(r) for r in rows]}

    def adjusted_bytes(self, i: int) -> bytes:
        """보정을 적용한 미리보기 (4단계) — 내보낼 때와 같은 계산."""
        im = apply_adjust(self.edit_base(i), self.photos[i].adjust)
        buf = io.BytesIO()
        (im if im.mode in ("RGB", "L") else im.convert("RGB")).save(buf, "JPEG", quality=88)
        return buf.getvalue()

    def api_edit_auto_level(self, req):
        im = self.edit_base(req["row"])
        curves, text = auto_levels(im, req.get("mode", "rgb"))
        return {"curves": curves, "text": text}

    def api_edit_auto_tilt(self, req):
        im = rotate(self.edit_base(req["row"]), int(req.get("rotate") or 0))
        tilt = detect_tilt(im)
        if req.get("flip"):                 # 기울기는 좌우 반전 뒤에 적용되므로 반대로
            tilt = -tilt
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
