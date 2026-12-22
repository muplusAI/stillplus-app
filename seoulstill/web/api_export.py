"""4단계 내보내기: 크기 · 형식 · 품질 · 메타데이터 · 보정 적용 후 새 파일로 저장."""
from __future__ import annotations

from pathlib import Path

from ..core.imaging import ExportSettings, export_one, target_size
from ..i18n import tr

PRESETS = [
    ("cafe", tr("네이버 카페용"), tr("긴 변 1600 · JPEG 85"), 1600, 85),
    ("sns", tr("SNS용"), tr("긴 변 1080 · JPEG 90"), 1080, 90),
    ("print", tr("인화 · 보관용"), tr("긴 변 4000 · JPEG 95"), 4000, 95),
]
FORMATS = ["JPEG", "PNG", "TIFF", "WEBP"]


def _settings(req) -> ExportSettings:
    fmt = req.get("fmt") if req.get("fmt") in FORMATS else "JPEG"
    return ExportSettings(long_edge=max(0, int(req.get("edge") or 0)), fmt=fmt,
                          quality=max(50, min(100, int(req.get("quality") or 85))),
                          no_upscale=bool(req.get("no_up", True)), keep_metadata=bool(req.get("meta", True)),
                          suffix=str(req.get("suffix") or ""))


class ExportApi:
    def api_export_init(self, _):
        return {"presets": [{"key": k, "name": n, "desc": d, "edge": e, "q": q} for k, n, d, e, q in PRESETS],
                "formats": FORMATS, "out": str(self.folder / "_web") if self.folder else "", "load": self.load_count}

    def api_export_summary(self, req):
        targets = self.targets()
        if not targets:
            return {"n": 0, "text": tr("1단계에서 폴더를 불러오세요.")}
        from PIL import Image
        try:
            with Image.open(targets[0].path) as im:
                w, h = im.size
                if im.getexif().get(0x0112, 1) in (5, 6, 7, 8):   # 세로로 돌려 찍은 사진
                    w, h = h, w
        except Exception:  # noqa: BLE001
            w = h = 0
        tw, th = target_size(w, h, _settings(req)) if w else (0, 0)
        edited = sum(1 for p in targets if p.adjust is not None and p.adjust.has_effect())
        row = next((i for i, p in enumerate(self.photos) if p is targets[0]), None)
        return {"n": len(targets), "w": w, "h": h, "tw": tw, "th": th, "edited": edited, "row": row,
                "text": tr("대상 {0}장\n예시 {1}×{2} → {3}×{4}").format(len(targets), w, h, tw, th)}

    def api_export_run(self, req):
        out = (req.get("out") or "").strip()
        targets = self.targets()
        if not targets or not out:
            return {"error": tr("저장 위치를 정하세요") if targets else tr("1단계에서 폴더를 불러오세요.")}
        s = _settings(req)
        use_adj = bool(req.get("adjust", True))

        def work(job):
            done, errors = [], []
            for i, p in enumerate(targets):
                if job.cancel:
                    break
                job.progress(tr("내보내는 중… {0}/{1} · {2}").format(i + 1, len(targets), p.name), i)
                try:
                    s.adjust = p.adjust if use_adj else None
                    dst = export_one(p.path, out, s)
                    if s.keep_metadata and self.et:
                        self.et.copy_tags(p.path, dst)
                    done.append(dst)
                    job.ok += 1
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{p.name}: {e}")
                    job.fail += 1
            job.n = len(targets)
            self.last_export = done
            if done:
                self.record("export", tr("내보내기 · {0}장").format(len(done)), [str(x) for x in done],
                            title=tr("내보내기"), detail=tr("{0} 폴더에 새로 만든 파일").format(Path(out).name or out),
                            count=len(done))
            job.msg = tr("{0}장 내보냄 → {1}").format(len(done), out)
            return {"done": len(done), "errors": errors[:20], "out": out, "msg": job.msg}

        self.start_job("export", work, total=len(targets))
        return {"total": len(targets)}

    def api_choose_out(self, req):
        return {"path": self._dialog("folder", req.get("start") or str(self.folder or ""))}
