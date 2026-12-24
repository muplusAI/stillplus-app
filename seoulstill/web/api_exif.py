"""1단계 불러오기 · EXIF: 폴더 열기, 사진별 값, 제외, 쓰기 미리보기, EXIF 쓰기, 촬영 메모, 작업 기록."""
from __future__ import annotations

import re
import time
from dataclasses import replace
from datetime import date
from pathlib import Path

from .. import i18n
from ..core import history, rollstate, sidecar
from ..core.library import human_size, scan_folder
from ..core.models import FrameInfo, is_scanner, push_pull_text, roll_to_tags, tag_text
from ..core.rollstate import differs, to_float
from ..i18n import tr


def parse_when(text: str):
    """'2026-04-05 14:30' → (date, '14:30'). 빈 값 → (None, ''). 형식이 틀리면 None."""
    t = (text or "").strip()
    if not t:
        return None, ""
    try:
        d = date.fromisoformat(t[:10])
    except ValueError:
        return None
    tm = re.search(r"(\d{1,2}):(\d{2})", t[10:])
    return d, (f"{int(tm.group(1)):02d}:{tm.group(2)}" if tm else "")


def frame_json(f: FrameInfo) -> dict:
    return {"when": (f.shot_date.isoformat() + (f" {f.time}" if f.time else "")) if f.shot_date else "",
            "f": f"{f.f_number:g}" if f.f_number else "", "s": f.exposure_time or "",
            "fl": f"{f.focal_length:g}" if f.focal_length else "", "place": f.place or "",
            "title": f.title or "", "rating": f.rating, "memo": f.memo or ""}


class ExifApi:
    # ------------------------------------------------------------ 최근에 쓴 장비 (고르기 목록 맨 위에 저절로)
    def recent_gear(self) -> dict:
        d = self._recent_gear()
        for c in self.presets.cameras:      # 렌즈가 붙어 있는 카메라(예전 '렌즈 일체형')는 그 렌즈로 시작
            if c.fixed_lens:
                d["pairs"].setdefault(c.name, c.fixed_lens)
        return d

    def _recent_gear(self) -> dict:
        d = i18n.setting("recent_gear")
        if isinstance(d, dict):
            return {**{k: [x for x in d.get(k) or [] if isinstance(x, str)] for k in ("camera", "lens", "film")},
                    "pairs": d.get("pairs") if isinstance(d.get("pairs"), dict) else {}}
        kits = self.presets.kits            # 처음 한 번: 예전 '내 조합'에 저장해 둔 장비로 시작
        uniq = lambda xs: list(dict.fromkeys(x for x in xs if x))  # noqa: E731
        return {"camera": uniq(k.camera for k in kits), "lens": uniq(k.lens for k in kits), "film": uniq(k.film for k in kits),
                "pairs": {k.camera: k.lens for k in kits if k.camera and k.lens}}

    def _remember_gear(self, r: dict) -> dict:
        d = self.recent_gear()
        for k in ("camera", "lens", "film"):
            v = str(r.get(k) or "")
            if v:
                d[k] = [v] + [x for x in d[k] if x != v][:7]
        if r.get("camera") and r.get("lens"):
            d["pairs"][r["camera"]] = r["lens"]
        i18n.set_setting("recent_gear", d)
        return d

    # ------------------------------------------------------------ 처음
    def presets_json(self) -> dict:
        ps = self.presets
        return {
            "cameras": [{"name": c.name, "mount": c.mount} for c in ps.cameras],
            "lenses": [{"name": l.name, "mount": l.mount} for l in ps.lenses],
            "films": [{"name": f.name, "iso": f.iso} for f in ps.films],
            "recent": self.recent_gear(),
        }

    def api_init(self, _):
        from .. import __version__
        from ..edition import PRO_ENABLED
        return {**self.presets_json(),
                "artist": str(i18n.setting("artist", "") or ""),
                "exiftool": self.et is not None,
                "exiftool_text": tr("ExifTool {0} 연결됨").format(self.et.version()) if self.et
                else tr("ExifTool 없음 — EXIF 읽기/쓰기 불가 (README 참고)"),
                "version": __version__, "lang": i18n.LANG, "pro": PRO_ENABLED, **self.look(),
                "license": self.api_license(None),
                "state": self.api_state(None) if self.folder else None}

    # ------------------------------------------------------------ 폴더 열기
    def api_open(self, req):
        folder = Path(req["path"])
        if not folder.is_dir():
            raise ValueError(tr("폴더가 없어요"))
        with self.lock:
            self.flush_save()                 # 앞 폴더에서 막 바꾼 값을 먼저 저장
            self.folder = folder
            self.photos = scan_folder(folder)
            self._read_exif()
            saved = sidecar.load_into(self.photos)
            roll = sidecar.read_doc(folder).get("roll")
            has_roll = isinstance(roll, dict)
            self.roll_req = rollstate.clean_roll(roll) if has_roll else rollstate.roll_from_exif(self.photos, self.presets)
            self.roll_dirty = False
            info = self.roll()
            # 롤 값까지 저장된 폴더면 저장한 사진별 값이 전부. 아니면 EXIF 에서 읽은 값 위에 저장한 값을 덮는다
            self.frames = [rollstate.frame_from_dict(saved[i], None if has_roll else rollstate.frame_from_exif(p, info))
                           if i in saved else rollstate.frame_from_exif(p, info) for i, p in enumerate(self.photos)]
            self.frames_touched = bool(saved)
            self.status = {}
            self.history = history.load(folder)
            self.last_export = []
            self.load_count += 1
            self._thumbs.clear()
        i18n.set_setting("last_folder", str(folder))
        self._recent_record()
        return self.api_state(None)

    # ------------------------------------------------------------ 최근 폴더 (홈 화면)
    def _recent_record(self) -> None:
        """썸네일 만들기가 느릴 수 있어 따로 돌린다 (폴더 열기를 기다리게 하지 않음)."""
        import threading
        from ..core import recent
        folder, photos = self.folder, list(self.photos)
        size = human_size(sum(p.size_bytes for p in photos))

        def run():
            try:
                recent.record(folder, photos, size)
            except Exception:  # noqa: BLE001 - 최근 목록은 실패해도 작업에는 영향 없음
                import logging
                logging.getLogger(__name__).exception("recent.record")
        threading.Thread(target=run, daemon=True).start()

    def api_recent(self, _):
        from ..core import recent
        return {"items": recent.listing()}

    def api_recent_remove(self, req):
        from ..core import recent
        recent.remove(req.get("path", ""))
        return self.api_recent(None)

    def _read_exif(self) -> None:
        if not (self.et and self.photos):
            return
        try:
            data = self.et.read([p.path for p in self.photos])
        except Exception:  # noqa: BLE001 - 읽기 실패해도 계속
            return
        by = {str(Path(d.get("SourceFile", "")).resolve()).lower(): d for d in data}
        for p in self.photos:
            p.exif = by.get(str(p.path.resolve()).lower(), {})

    def api_state(self, _):
        with self.lock:
            ps = self.photos
            return {
                "folder": self.folder.name if self.folder else "",
                "path": str(self.folder or ""),
                "size": human_size(sum(p.size_bytes for p in ps)),
                "photos": [self._row(i) for i in range(len(ps))],
                "history": len(self.history),
                "roll": rollstate.clean_roll(self.roll_req),
                "now": self._now(),
                "load": self.load_count,
                "memo": self._memo_info(),
            }

    def _now(self) -> dict:
        """파일에 이미 들어 있는 값(폴더 전체) — '정보 입력'의 빈칸에 '그대로 · 값'으로 보인다."""
        if not self.photos:
            return {}
        rows = [x for g in self.api_photo_info({"rows": []})["groups"] for x in g["rows"]]
        val = {x.get("key"): x["val"] for x in rows}
        return {"camera": val.get("Model", ""), "lens": val.get("LensModel", ""), "film": val.get("XPKeywords", ""), "iso": val.get("ISO", ""),
                "date": self._merged([p.shot_date.isoformat() if p.shot_date else "" for p in self.photos])["val"], "title": val.get("XPTitle", "")}

    def _row(self, i: int) -> dict:
        p = self.photos[i]
        st = self.mark(i)
        e = p.adjust is not None and p.adjust.has_effect()
        return {"i": i, "name": p.name, "ex": p.excluded, "frame": frame_json(self.frames[i]),
                "st": st[0], "err": st[1], "edited": e,
                "xdate": p.shot_date.isoformat() if p.shot_date else "",
                "v": int(p.mtime.timestamp())}

    def tags_for(self, i: int, roll=None, memo_desc: bool = True) -> dict:
        """이 사진에 쓸 태그. 날짜가 파일과 같고 시각을 따로 안 넣었으면 파일에 있던 시각을 지킨다."""
        roll, p, f = roll or self.roll(), self.photos[i], self.frames[i]
        t = roll_to_tags(roll, replace(f, memo_in_description=memo_desc))
        raw = str(p.exif.get("DateTimeOriginal") or "")
        if "DateTimeOriginal" in t and not f.time and len(raw) >= 16 and raw[:10] == str(t["DateTimeOriginal"])[:10]:
            t["DateTimeOriginal"] = t["CreateDate"] = raw[:19]
        return t

    def mark(self, i: int) -> list:
        """[표시, 오류] — '…' 쓰는 중 · '✗' 실패 · '✓' 써 있음 · '~' 쓴 뒤 값이 바뀜 · '' 아직."""
        st = self.status.get(i)
        if st and st[0] in ("…", "✗"):
            return st
        return [rollstate.written_state(self.photos[i].exif, self.tags_for(i), self.presets, known=bool(st)), ""]

    def _touched(self) -> None:
        self.frames_touched = True
        self.schedule_save()

    # ------------------------------------------------------------ 사진별 값 · 제외
    def api_set(self, req):
        """rows 의 사진별 값을 바꾼다. key: title · rating · f · s · when · memo · fl · place."""
        rows, key, val = req["rows"], req["key"], req.get("val")
        with self.lock:
            if key == "when":
                got = parse_when(val)
                if got is None:
                    return {"error": tr("날짜 형식이 맞지 않아요 (예: 2026-04-05 14:30)"), "rows": [self._row(r) for r in rows]}
            for r in rows:
                f = self.frames[r]
                if key == "title":
                    f.title = (val or "").strip()
                elif key == "rating":
                    f.rating = None if val is None else max(0, min(5, int(val)))
                elif key == "f":
                    f.f_number = to_float(val)
                elif key == "s":
                    f.exposure_time = (val or "").strip() or None
                elif key == "fl":
                    f.focal_length = to_float(val)
                elif key == "when":
                    f.shot_date, f.time = got
                elif key == "memo":
                    f.memo = (val or "").strip()
                elif key == "place":
                    if (val or "").strip() != f.place:
                        f.place, f.lat, f.lon = (val or "").strip(), None, None
            self._touched()
            return {"rows": [self._row(r) for r in rows]}

    def api_set_cells(self, req):
        """표에 여러 칸을 한 번에 붙여넣기. cells = [[번호, 항목, 값], ...] — 형식이 틀린 칸은 건너뛰고 수를 알려 준다."""
        done, bad = set(), 0
        with self.lock:
            for r, key, val in req.get("cells") or []:
                if not 0 <= r < len(self.frames):
                    continue
                val = str(val).strip()
                if key == "rating":
                    if val and not (val.isdigit() and int(val) <= 5):
                        bad += 1
                        continue
                    val = int(val) if val else None
                if "error" in self.api_set({"rows": [r], "key": key, "val": val}):
                    bad += 1
                else:
                    done.add(r)
            return {"rows": [self._row(r) for r in sorted(done)], "bad": bad}

    def api_revert(self, req):
        with self.lock:
            for r in req["rows"]:
                self.frames[r] = FrameInfo()
            self._touched()
            return {"rows": [self._row(r) for r in req["rows"]]}

    def api_copy_down(self, _):
        """표 보기: 첫 사진에 있는 값을 나머지 사진에 복사."""
        with self.lock:
            if len(self.frames) < 2:
                return {"rows": []}
            first = self.frames[0]
            for f in self.frames[1:]:
                for attr in ("shot_date", "time", "f_number", "exposure_time", "focal_length", "place", "lat", "lon",
                             "title", "rating", "memo"):
                    v = getattr(first, attr)
                    if v not in (None, ""):
                        setattr(f, attr, v)
            self._touched()
            return {"rows": [self._row(r) for r in range(len(self.frames))]}

    def api_exclude(self, req):
        with self.lock:
            on = not all(self.photos[r].excluded for r in req["rows"])
            for r in req["rows"]:
                self.photos[r].excluded = on
            self.schedule_save()
            return {"on": on, "rows": [self._row(r) for r in req["rows"]]}

    def api_photo_info(self, req):
        """'사진 정보' — 파일에 들어 있는 값(old)과, 넣었지만 아직 안 쓴 값(new). rows 가 비면 폴더 전체."""
        with self.lock:
            rows = [r for r in req.get("rows") or [] if 0 <= r < len(self.photos)] or list(range(len(self.photos)))
            ps = [self.photos[r] for r in rows]
            roll = self.roll()
            tags = [{} if self.photos[r].excluded else self.tags_for(r, roll) for r in rows]
        films = {f.name for f in self.presets.films}
        text = lambda k: lambda ex: str(ex.get(k) if ex.get(k) is not None else "").strip()  # noqa: E731

        def film(ex):
            v = text("XPKeywords")(ex)
            return v if v in films else ""

        def other_tags(ex):
            v = text("XPKeywords")(ex)
            return "" if v in films else v

        def when(ex):
            v = text("DateTimeOriginal")(ex)
            return v[:10].replace(":", "-") + v[10:16] if len(v) >= 10 else v

        def fnum(ex):
            n = to_float(ex.get("FNumber"))
            return f"f/{n:g}" if n else ""

        def focal(ex):
            n = to_float(ex.get("FocalLength"))
            return f"{n:g}mm" if n else ""

        def scanner(ex):
            return " ".join(x for x in (text("Make")(ex), text("Model")(ex)) if x) if is_scanner(ex) else ""

        def camera(ex):
            if is_scanner(ex):
                return ""
            make, model = text("Make")(ex), text("Model")(ex)
            return model if not make or model.lower().startswith(make.lower()) else f"{make} {model}".strip()

        def note(ex):
            v = text("UserComment")(ex) or text("XPComment")(ex)
            return "" if v == film(ex) else v
        # (이름, 보여 줄 값, 새 값과 비교할 태그, 비어도 보이기)
        groups = [
            (tr("장비"), [(tr("카메라"), camera, "Model", True), (tr("렌즈"), text("LensModel"), "LensModel", True), (tr("필름"), film, "XPKeywords", True), (tr("스캐너"), scanner, "", False)]),
            (tr("촬영"), [(tr("촬영 일시"), when, "DateTimeOriginal", True), (tr("조리개"), fnum, "FNumber", True), (tr("셔터"), text("ExposureTime"), "ExposureTime", True),
                        ("ISO", text("ISO"), "ISO", True), (tr("초점거리"), focal, "FocalLength", False), (tr("위치"), text("City"), "", False), ("GPS", text("GPSPosition"), "", False)]),
            (tr("설명"), [(tr("제목"), text("XPTitle"), "XPTitle", False), (tr("주제"), text("XPSubject"), "XPSubject", False), (tr("등급"), text("Rating"), "Rating", False),
                        (tr("메모"), note, "", False), (tr("태그"), other_tags, "", False), (tr("작가"), text("Artist"), "Artist", False), (tr("저작권"), text("Copyright"), "", False)]),
        ]
        out, pending, seen = [], set(), False
        for title, fields in groups:
            lines = []
            for label, show, tag, always in fields:
                vals = [show(p.exif) for p in ps]
                if tag == "Rating":
                    vals = ["" if v == "0" else v for v in vals]
                line = {"label": label, "key": tag, **self._merged(vals)}
                seen = seen or bool(line["val"] and show is not scanner)
                if tag == "Rating" and line["val"].isdigit():
                    line["stars"] = min(5, int(line["val"]))
                news = {}
                for r, p, t in zip(rows, ps, tags):
                    if tag and tag in t and differs(tag, p.exif.get(tag), t[tag]) and not (tag == "Rating" and not t[tag] and not to_float(p.exif.get(tag))):
                        news[r] = show({**p.exif, **({"Make": ""} if tag == "Model" else {}), **t}) or tr("(지움)")
                if news:
                    pending |= set(news)
                    v = set(news.values())
                    line["new"] = (v.pop() if len(v) == 1 else tr("여러 값")) + (tr(" · {0}장").format(len(news)) if len(news) < len(ps) else "")
                if always or line["val"] or news:
                    lines.append(line)
            out.append({"title": title, "rows": lines})
        size = self._merged([f"{ex.get('ImageWidth')} × {ex.get('ImageHeight')}" if ex.get("ImageWidth") else "" for ex in (p.exif for p in ps)])
        files = [{"label": tr("해상도"), **size}, {"label": tr("용량"), "val": human_size(sum(p.size_bytes for p in ps))}]
        if len(ps) == 1:
            files.append({"label": tr("파일 날짜"), "val": ps[0].mtime.strftime("%Y-%m-%d %H:%M")})
        out.append({"title": tr("파일"), "rows": files})
        return {"groups": out, "pending": len(pending), "empty": not seen}

    @staticmethod
    def _merged(vals: list[str]) -> dict:
        """여러 장의 값 하나로 — 모두 같으면 그 값, 다르면 '여러 값 (n가지)' + 풍선 도움말에 목록."""
        have = [v for v in vals if v]
        kinds = list(dict.fromkeys(have))
        if len(kinds) > 1:
            tip = "\n".join(kinds[:12]) + ("\n…" if len(kinds) > 12 else "")
            return {"val": tr("여러 값 ({0}가지)").format(len(kinds)), "multi": True, "tip": tip}
        if kinds and len(have) < len(vals):
            return {"val": tr("{0} ({1}장)").format(kinds[0], len(have)), "tip": tr("{0}장 중 {1}장에만 있어요").format(len(vals), len(have))}
        return {"val": kinds[0] if kinds else ""}

    # ------------------------------------------------------------ 롤 정보 · 미리보기
    def api_push(self, req):
        f = self.presets.film(req.get("film") or "")
        iso = int(req["iso"]) if str(req.get("iso") or "").isdigit() else None
        return {"text": push_pull_text(f.iso, iso) if f else ""}

    def api_preview(self, req):
        with self.lock:
            if req.get("roll") is not None:
                self.roll_req = dict(req["roll"])
            if not self.frames:
                return {"tags": []}
            r = min(req.get("row") or 0, len(self.frames) - 1)
            tags = self.tags_for(r, memo_desc=req.get("memo_desc", True))
            return {"row": r, "tags": [[k, tag_text(k, v)] for k, v in tags.items()]}

    # ------------------------------------------------------------ 쓰기 전 확인: 파일에 이미 있는 값이 무엇으로 바뀌는지
    def api_write_plan(self, req):
        with self.lock:
            if req.get("roll") is not None:
                self.roll_req = dict(req["roll"])
            roll = self.roll()
            labels = {"Model": tr("카메라"), "LensModel": tr("렌즈"), "XPKeywords": tr("필름"), "DateTimeOriginal": tr("촬영일"),
                      "XPTitle": tr("제목"), "XPSubject": tr("주제"), "Rating": tr("등급")}
            found: dict[str, list] = {}
            n = nodate = 0
            for i, p in enumerate(self.photos):
                if p.excluded:
                    continue
                n += 1
                t = self.tags_for(i, roll)
                nodate += "DateTimeOriginal" not in t and p.shot_date is None
                for k in labels:
                    old = str(p.exif.get(k) if p.exif.get(k) is not None else "").strip()
                    if k not in t or not old or (k == "Rating" and old == "0") or not differs(k, old, t[k]):
                        continue
                    a, b = old, str(t[k])
                    if k == "Model" and is_scanner(p.exif):
                        continue                     # 스캐너 이름이 카메라 이름으로 바뀌는 것은 늘 하는 일이라 경고하지 않음
                    if k == "DateTimeOriginal":
                        a, b = a[:10].replace(":", "-"), b[:10].replace(":", "-")
                        if a == b:
                            continue
                    found.setdefault(k, []).append((a, b))
            changes = []
            for k, v in found.items():
                olds, news = {a for a, _b in v}, {b for _a, b in v}
                changes.append({"label": labels[k], "n": len(v), "old": v[0][0] if len(olds) == 1 else tr("여러 값"),
                                "new": (v[0][1] or tr("(지움)")) if len(news) == 1 else tr("여러 값")})
            return {"n": n, "nodate": nodate, "changes": changes,
                    "camera": roll.camera.name if roll.camera else "",
                    "lens": roll.lens.name if roll.lens else "",
                    "film": roll.film.name if roll.film else "", "iso": roll.exposure_iso or (roll.film.iso if roll.film else None), "date": roll.start.isoformat() if roll.start else ""}

    # ------------------------------------------------------------ EXIF 쓰기 (뒤에서 실행, 화면은 status 로 확인)
    def api_write(self, req):
        if self.et is None:
            return {"error": tr("ExifTool을 찾지 못했어요")}
        with self.lock:
            j = self.jobs.get("write")
            if j and not j.done:
                return {"error": tr("이미 쓰는 중이에요")}
            if req.get("roll") is not None:
                self.roll_req = dict(req["roll"])
            roll = self.roll()
            try:
                from ..core import recent
                recent.update(self.folder, camera=roll.camera.name if roll.camera else "",
                              lens=roll.lens.name if roll.lens else "",
                              film=roll.film.name if roll.film else "")
            except Exception:  # noqa: BLE001
                pass
            memo_desc = req.get("memo_desc", bool(i18n.setting("write_memo_desc", True)))
            jobs = [(i, p, self.tags_for(i, roll, memo_desc))
                    for i, p in enumerate(self.photos) if not p.excluded]
            self.status = {}
            self.roll_dirty = self.frames_touched = True      # 쓴 값은 다시 열어도 그대로 보이게
            self.schedule_save()
        backup = bool(req.get("backup", i18n.setting("write_backup", False)))
        self.start_job("write", lambda job: self._write(job, jobs, backup), total=len(jobs))
        return {"total": len(jobs), "recent": self._remember_gear(self.roll_req)}

    def _write(self, job, jobs, backup):
        undo = []
        try:
            names = sorted({k for _i, _p, t in jobs for k in t})
            before = self.et.read_values([p.path for _i, p, _t in jobs], names)
        except Exception:  # noqa: BLE001
            before = {}
        for i, p, tags in jobs:
            if job.cancel:
                break
            self.status[i] = ["…", ""]
            try:
                self.et.write([p.path], tags, backup=backup)
                if str(p.path) in before:
                    undo.append({"path": str(p.path), "old": {k: before[str(p.path)].get(k) for k in tags}})
                p.exif.update({k: v for k, v in tags.items() if ":" not in k})
                self.status[i] = ["✓", ""]
                job.ok += 1
            except Exception as e:  # noqa: BLE001
                self.status[i] = ["✗", str(e)[:300]]
                job.fail += 1
            job.n = job.ok + job.fail
        if undo:
            self.record("exif", tr("EXIF 쓰기 · {0}장").format(len(undo)), undo, title=tr("EXIF 쓰기"),
                        detail=tr("원본은 _original 폴더에 백업") if backup else tr("백업 없이 씀"), count=len(undo))
        skipped = job.total - job.ok - job.fail
        job.msg = tr("{0}장 쓰기 완료").format(job.ok) + (tr(", {0}장 실패").format(job.fail) if job.fail else "") + \
            (tr(", {0}장은 중지로 건너뜀").format(skipped) if skipped else "") + \
            tr(" · {0:.1f}초").format(time.time() - job.t0)
        return None

    def api_status(self, _):
        j = self.jobs.get("write")
        if not j:
            return {"running": False}
        return {**j.as_dict(), "st": {str(i): v for i, v in self.status.items()}}

    def api_stop(self, _):
        j = self.jobs.get("write")
        if j:
            j.cancel = True
        return {}

    # ------------------------------------------------------------ 촬영 메모 (Pro 가 덮어씀 — seoulstill/pro/api_memo.py)
    def _memo_info(self):
        return None

    # ------------------------------------------------------------ 작업 기록
    def api_history(self, _):
        target = history.last_undoable(self.history)
        return {"folder": self.folder.name if self.folder else "",
                "items": [{"time": e.time, "step": e.step, "kind": e.kind, "text": e.text, "title": e.title or e.text,
                           "detail": e.detail if e.title else "", "count": e.count, "undone": e.undone,
                           "undoable": e.kind in history.UNDOABLE, "next": e is target}
                          for e in reversed(self.history)],
                "next": target.text if target else ""}

    def api_undo(self, _):
        with self.lock:
            e = history.last_undoable(self.history)
            if e is None:
                return {"error": tr("되돌릴 작업이 없어요")}
            try:
                moved = history.undo(e, self.et)
            except Exception as ex:  # noqa: BLE001
                return {"error": tr("되돌리지 못했어요: {0}").format(ex)}
            finally:
                history.save(self.folder, self.history)
            if moved:
                for p in self.photos:
                    p.path = Path(moved.get(str(p.path), str(p.path)))
                self.save_adjustments()       # 이름/위치가 돌아간 사진의 보정 · 사진별 값도 따라가게
            if e.kind == "exif":              # 되돌린 EXIF 다시 읽어 화면 값도 맞춤
                self.status = {}
                self._read_exif()             # 넣어 둔 값은 그대로 두고 (다시 쓸 수 있게) 표시만 '기록 전'으로
            if e.kind == "export":
                self.last_export = [p for p in self.last_export if p.exists()]
        return {"undone": e.text, "state": self.api_state(None)}
