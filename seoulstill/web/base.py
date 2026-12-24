"""웹 화면 백엔드의 공통 부분: 불러온 폴더 · 사진 · 작업 기록 · 뒤에서 도는 작업 · 창(파일 고르기) · 설정.

화면(JS)은 /api/<이름> 으로 api_<이름>(요청) 을 부른다. 단계별 기능은 api_*.py 에 나눠 두고
server.Backend 가 이 클래스들을 한데 묶는다.
"""
from __future__ import annotations

import io
import os
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import date
from pathlib import Path

from .. import i18n
from ..core import history, rollstate, sidecar, updates
from ..core.exiftool import ExifTool, ExifToolNotFound
from ..core.models import FrameInfo, RollInfo
from ..core.presets import PresetStore, config_dir
from ..i18n import tr



def _mac_app_bundle() -> Path | None:
    """빌드한 Mac 앱이면 Still+.app 폴더 (…/StillPlus.app/Contents/MacOS/StillPlus → …/StillPlus.app)."""
    if sys.platform != "darwin" or not getattr(sys, "frozen", False):
        return None
    p = Path(sys.executable).resolve()
    return p.parents[2] if p.parent.name == "MacOS" and p.parents[2].suffix == ".app" else None

class Job:
    """오래 걸리는 일 하나 (EXIF 쓰기 · 내보내기 · 업로드 · 로그인 · 네거 변환). 화면은 api_job 으로 살핀다."""

    def __init__(self, name: str, total: int = 0):
        self.name, self.total = name, total
        self.n = self.ok = self.fail = 0
        self.msg = ""
        self.done = False
        self.cancel = False
        self.error = ""
        self.result: object = None
        self.t0 = time.time()

    def progress(self, msg: str = "", n: int | None = None) -> None:
        self.msg = msg or self.msg
        if n is not None:
            self.n = n

    def as_dict(self) -> dict:
        return {"name": self.name, "running": not self.done, "total": self.total, "n": self.n, "ok": self.ok,
                "fail": self.fail, "msg": self.msg, "error": self.error, "result": self.result,
                "elapsed": round(time.time() - self.t0, 1)}


class Core:
    def __init__(self, presets: PresetStore | None = None, exiftool: ExifTool | None | bool = True):
        self.presets = presets or PresetStore()
        if exiftool is True:
            try:
                exiftool = ExifTool()
            except ExifToolNotFound:
                exiftool = None
        self.et: ExifTool | None = exiftool or None
        self.folder: Path | None = None
        self.photos: list = []
        self.frames: list[FrameInfo] = []
        self.status: dict[int, list] = {}     # EXIF 쓰기: 번호 → ['…'|'✓'|'✗', 오류]
        self.history: list[history.Entry] = []
        self.roll_req: dict = {}              # 1단계 '롤 전체' 값 (화면이 바뀔 때마다 보내 줌)
        self.last_export: list[Path] = []
        self.jobs: dict[str, Job] = {}
        self.lock = threading.RLock()
        self.updates = updates.Checker()     # 업데이트 확인 (뒤에서 도는 확인은 __main__ 이 start)
        self._thumbs: dict[tuple, bytes] = {}
        self._files: dict[str, Path] = {}     # 썸네일로 보여 줄 수 있는 파일 (업로드 목록 등) — 아무 파일이나 열지 않게
        self.frames_touched = False           # 사진별 값을 사용자가 넣었는지 (넣었을 때만 저장)
        self.roll_dirty = False               # 롤 값이 바뀌어 저장해야 하는지
        self._save_timer: threading.Timer | None = None
        self.window = None                    # pywebview 창
        self.load_count = 0

    # ------------------------------------------------------------ 작업 기록
    def record(self, kind: str, text: str, data: list, title: str = "", detail: str = "", count: int = 0) -> None:
        """text = 한 줄 요약(되돌리기 안내에 씀), title · detail · count = 작업 기록 창의 두 줄 + 장수"""
        if not self.folder:
            return
        with self.lock:
            self.history.append(history.make(kind, text, data, title=title, detail=detail, count=count))
            history.save(self.folder, self.history)

    def save_adjustments(self) -> None:
        """보정 · 제외 · 1단계에서 넣은 값을 .stillplus.json 에. 넣은 값이 없으면 보정 · 제외만."""
        with self.lock:
            if self.roll_dirty and self.folder:
                sidecar.set_key(self.folder, "roll", rollstate.clean_roll(self.roll_req))
                self.roll_dirty = False
            sidecar.save(self.photos, [rollstate.frame_to_dict(f) for f in self.frames] if self.frames_touched else None)

    def schedule_save(self) -> None:
        """값이 계속 바뀌는 동안은 미루고, 잠깐 멈췄을 때 한 번만 저장."""
        if self._save_timer:
            self._save_timer.cancel()
        self._save_timer = threading.Timer(0.8, self.save_adjustments)
        self._save_timer.daemon = True
        self._save_timer.start()

    def flush_save(self) -> None:
        """미뤄 둔 저장이 있으면 지금 저장 (다른 폴더를 열기 전 · 단계를 옮길 때)."""
        t, self._save_timer = self._save_timer, None
        if t:
            t.cancel()
            self.save_adjustments()

    def sync_photos(self) -> None:
        """사진별 촬영일 · 제목을 Photo 에도 — 파일명 · 폴더 정리가 EXIF 쓰기와 같은 값을 쓰게."""
        for p, f in zip(self.photos, self.frames):
            p.own_date, p.own_title = f.shot_date, f.title

    def targets(self) -> list:
        return [p for p in self.photos if not p.excluded]

    # ------------------------------------------------------------ 롤 정보
    def roll(self, r: dict | None = None) -> RollInfo:
        r = self.roll_req if r is None else r
        ps = self.presets
        film = ps.film(r.get("film") or "")
        iso = int(r["iso"]) if str(r.get("iso") or "").isdigit() else None
        try:
            start = date.fromisoformat(r.get("date") or "")
        except ValueError:
            start = None
        return RollInfo(camera=ps.camera(r.get("camera") or ""), lens=ps.lens(r.get("lens") or ""), film=film,
                        exposure_iso=iso if iso and not (film and iso == film.iso) else None, start=start,
                        artist=str(i18n.setting("artist", "") or "").strip(),
                        title=(r.get("title") or "").strip(), subject=(r.get("subject") or "").strip(),
                        rating=r.get("rating"))

    def api_roll(self, req):
        """save = 사용자가 바꾼 값 (폴더에 저장). 사진마다 '쓴 뒤 값이 바뀌었는지' 표시를 돌려준다."""
        with self.lock:
            self.roll_req = dict(req.get("roll") or {})
            if req.get("save") and self.folder:
                self.roll_dirty = True
                self.schedule_save()
            return {"st": [self.mark(i)[0] for i in range(len(self.photos))]}

    # ------------------------------------------------------------ 뒤에서 도는 작업
    def start_job(self, name: str, fn, total: int = 0) -> Job:
        """fn(job) 을 뒤에서 실행. 끝나면 job.result 에 돌려준 값, 실패하면 job.error."""
        old = self.jobs.get(name)
        if old and not old.done:
            raise RuntimeError(tr("이미 진행 중이에요"))
        job = Job(name, total)
        self.jobs[name] = job

        def run():
            try:
                job.result = fn(job)
            except Exception as e:  # noqa: BLE001
                job.error = str(e) or e.__class__.__name__
            finally:
                job.done = True
        threading.Thread(target=run, daemon=True).start()
        return job

    def api_job(self, req):
        j = self.jobs.get(req.get("name", ""))
        return j.as_dict() if j else {"running": False, "missing": True}

    def api_job_stop(self, req):
        j = self.jobs.get(req.get("name", ""))
        if j:
            j.cancel = True
        return {}

    # ------------------------------------------------------------ 창: 폴더 · 파일 고르기, 열기
    def _dialog(self, kind: str, start: str = "", types: tuple = (), name: str = ""):
        if self.window is None:
            return None
        import webview
        fd = getattr(webview, "FileDialog", None)
        k = {"folder": getattr(fd, "FOLDER", None) or getattr(webview, "FOLDER_DIALOG", 20),
             "open": getattr(fd, "OPEN", None) or getattr(webview, "OPEN_DIALOG", 10),
             "open_many": getattr(fd, "OPEN", None) or getattr(webview, "OPEN_DIALOG", 10),
             "save": getattr(fd, "SAVE", None) or getattr(webview, "SAVE_DIALOG", 30)}[kind]
        kw: dict = {"directory": start or str(self.folder or "")}
        if types:
            kw["file_types"] = types
        if kind == "open_many":
            kw["allow_multiple"] = True
        if kind == "save":
            kw["save_filename"] = name
        res = self.window.create_file_dialog(k, **kw)
        if not res:
            return None
        if kind == "open_many":
            return [str(x) for x in res]
        return str(res[0] if isinstance(res, (list, tuple)) else res)

    def api_choose_folder(self, req):
        return {"path": self._dialog("folder", req.get("start") or "")}

    def api_open_path(self, req):
        """폴더 · 파일을 탐색기(Finder)로 연다."""
        p = Path(req.get("path") or "")
        if not p.exists():
            return {"error": tr("찾을 수 없어요: {0}").format(p)}
        if sys.platform == "win32":
            os.startfile(str(p))  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(p)])  # noqa: S603, S607
        else:
            subprocess.Popen(["xdg-open", str(p)])  # noqa: S603, S607
        return {}

    def api_path_exists(self, req):
        p = str(req.get("path") or "").strip()
        return {"exists": bool(p) and Path(p).exists()}

    # ------------------------------------------------------------ 업데이트 확인 (core/updates.py)
    def api_update_state(self, _):
        """지금 상태. first = 이 새 버전을 처음 알리는 때 (화면이 '새 버전' 알림을 한 번 띄움)."""
        return {**self.updates.to_json(i18n.LANG), "first": self.updates.notified_once()}

    def api_update_check(self, _):
        self.updates.check(manual=True)
        return self.updates.to_json(i18n.LANG)

    def api_update_skip(self, _):
        self.updates.skip()
        return self.updates.to_json(i18n.LANG)

    def api_update_auto(self, req):
        self.updates.set_auto(bool(req.get("on")))
        return self.updates.to_json(i18n.LANG)

    def api_open_url(self, req):
        url = str(req.get("url") or "")
        if not url.startswith(("https://", "http://", "mailto:")):
            return {"error": tr("열 수 없는 주소예요")}
        webbrowser.open(url)
        return {}

    # ------------------------------------------------------------ 썸네일 (사진 번호 또는 등록한 파일)
    def register_file(self, path: Path) -> str:
        key = format(abs(hash(str(path))), "x")
        self._files[key] = Path(path)
        return key

    def image_bytes(self, path: Path, w: int) -> bytes:
        key = (str(path), path.stat().st_mtime, w)
        if key not in self._thumbs:
            from PIL import Image, ImageOps
            with Image.open(path) as im:
                im.draft("RGB", (w * 2, w * 2))          # JPEG는 줄여서 읽어 빠르게
                im = ImageOps.exif_transpose(im)
                if im.mode in ("I;16", "I;16B", "I;16L", "I"):
                    im = im.point(lambda v: v / 256).convert("L")
                if im.mode not in ("RGB", "L"):
                    im = im.convert("RGB")
                im.thumbnail((w, w))
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=85)
            if w > 800:                  # 크게 보기용은 메모리에 쌓지 않는다 (화면이 잠시 기억함)
                return buf.getvalue()
            if len(self._thumbs) > 1500:
                self._thumbs.clear()
            self._thumbs[key] = buf.getvalue()
        return self._thumbs[key]

    def thumb(self, i: int, w: int) -> bytes:
        return self.image_bytes(self.photos[i].path, w)

    def full_bytes(self, i: int) -> bytes:
        """원본 크기 그대로 (TIFF 도 볼 수 있게 JPEG 로)."""
        from ..core.imaging import open_rgb
        buf = io.BytesIO()
        open_rgb(self.photos[i].path).save(buf, "JPEG", quality=92)
        return buf.getvalue()

    def file_thumb(self, key: str, w: int) -> bytes:
        return self.image_bytes(self._files[key], w)

    # ------------------------------------------------------------ 화면 오류 기록 (stillplus.log)
    def api_log_js(self, req):
        import logging
        logging.getLogger("js").warning(str(req.get("msg", ""))[:2000])
        return {}

    # ------------------------------------------------------------ 번역 (화면 문구 카탈로그)
    def api_catalog(self, _):
        from ..edition import PRO_ENABLED
        return {"lang": i18n.LANG, "cat": i18n._CATALOG, "pro": PRO_ENABLED, **self.look()}

    # ------------------------------------------------------------ 설정 (일반)
    def api_settings(self, _):
        from .. import __app_name__, __version__
        return {"name": __app_name__, "language": i18n.saved_choice(), "lang": i18n.LANG,
                "languages": [["system", tr("시스템 언어 따르기")]] + [[k, v] for k, v in i18n.LANGUAGES.items()],
                "artist": str(i18n.setting("artist", "") or ""), "reopen": bool(i18n.setting("reopen_last", True)),
                "write_backup": bool(i18n.setting("write_backup", False)), "write_memo_desc": bool(i18n.setting("write_memo_desc", True)),
                **self.look(),
                "themes": [["dark", tr("어두운 화면")], ["light", tr("밝은 화면")], ["system", tr("시스템 설정 따르기")]],
                "sizes": [["m", tr("보통")], ["l", tr("크게")], ["xl", tr("아주 크게")]],
                "version": __version__, "config": str(config_dir()),
                "exiftool": (tr("{0} 연결됨").format(self.et.version()) if self.et
                             else tr("없음 — EXIF 읽기/쓰기 불가 (vendor 폴더 확인)"))}

    def api_set_setting(self, req):
        key, val = req.get("key"), req.get("value")
        if key == "artist":
            i18n.set_setting("artist", str(val or "").strip())
        elif key == "reopen":
            i18n.set_setting("reopen_last", bool(val))
        elif key in ("write_backup", "write_memo_desc"):
            i18n.set_setting(key, bool(val))
        elif key == "theme" and val in ("dark", "light", "system"):
            i18n.set_setting("web_theme", val)
        elif key == "fz" and val in ("m", "l", "xl"):
            i18n.set_setting("web_font_size", val)
        elif key == "language":
            if val not in (*i18n.LANGUAGES, "system"):
                return {"error": "language"}
            i18n.save_choice(val)
            target = val if val in i18n.LANGUAGES else i18n.system_language()
            title, text, yes, later = i18n.RESTART_TEXT.get(target, i18n.RESTART_TEXT["en"])
            return {"restart": target != i18n.LANG, "title": title, "text": text, "yes": yes, "later": later}
        else:
            return {"error": "key"}
        return {}

    @staticmethod
    def look() -> dict:
        """화면 테마 · 글자 크기 (웹 화면 판 설정)."""
        return {"theme": str(i18n.setting("web_theme", "dark") or "dark"),
                "fz": str(i18n.setting("web_font_size", "m") or "m")}

    def api_restart(self, _):
        """같은 방식으로 앱을 다시 띄우고 이 창을 닫는다 (언어 바꾸기)."""
        self.save_adjustments()
        args = [a for a in sys.argv[1:] if a.startswith("-")] + ([str(self.folder)] if self.folder else [])
        app = _mac_app_bundle()
        if app:            # Mac .app 은 'open -n' 으로 새로 띄워야 Dock · 메뉴 막대가 제대로 붙는다
            cmd, cwd = ["open", "-n", str(app), "--args", *args], str(app.parent)
        elif getattr(sys, "frozen", False):
            cmd, cwd = [sys.executable, *args], str(Path(sys.executable).parent)
        else:
            cmd, cwd = [sys.executable, "-m", "seoulstill.web", *args], str(Path(__file__).resolve().parents[2])
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen(cmd, cwd=cwd, creationflags=flags)  # noqa: S603
        if self.window is not None:
            threading.Timer(0.3, self.window.destroy).start()
        return {}

    # ------------------------------------------------------------ 라이선스 — 무료판 기본값 (Pro 가 덮어씀: seoulstill/pro/api_license.py)
    def api_license(self, _):
        return {"text": tr("무료 · 1~4단계 사용 중"), "tone": "", "trial_used": False, "is_pro": False,
                "trial_days": 0, "max_devices": 0, "features": {}}
