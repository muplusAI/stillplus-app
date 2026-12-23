"""웹 화면판 실행: python -m seoulstill.web [폴더]

pywebview 가 Windows 내장 Edge(WebView2) 엔진으로 화면을 띄운다.
--browser 를 주면 창 대신 기본 브라우저로 연다 (화면 확인 · 개발용).
"""
from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

from .. import __app_name__, __version__
from ..resources import asset
from .server import Backend, make_server


def _window_title() -> str:
    return f"{__app_name__} {__version__}"


def _set_app_id() -> None:
    """작업 표시줄에서 python.exe 가 아닌 Still+ 로 따로 묶이게 (Windows)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MUPLUS.StillPlus")
    except Exception:  # noqa: BLE001
        pass


def _set_window_icon(window) -> None:
    """창 · 작업 표시줄 아이콘을 Still+ 아이콘으로 (기본은 python.exe 아이콘)."""
    ico = asset("icon.ico")
    if sys.platform != "win32" or not ico:
        return
    try:
        import ctypes
        user32 = ctypes.windll.user32
        user32.LoadImageW.restype = ctypes.c_void_p
        user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
        try:
            hwnd = window.native.Handle.ToInt64()
        except Exception:  # noqa: BLE001
            hwnd = user32.FindWindowW(None, _window_title())   # 실제 창 제목과 같아야 찾음
        if not hwnd:
            return
        WM_SETICON, IMAGE_ICON, LR_LOADFROMFILE = 0x0080, 1, 0x0010
        small, big = user32.GetSystemMetrics(49) or 16, user32.GetSystemMetrics(11) or 32  # 화면 배율에 맞는 크기
        for kind, size in ((0, small), (1, big)):  # ICON_SMALL, ICON_BIG
            h = user32.LoadImageW(None, str(ico), IMAGE_ICON, size, size, LR_LOADFROMFILE)
            if h:
                user32.SendMessageW(hwnd, WM_SETICON, kind, h)
    except Exception:  # noqa: BLE001
        pass


def _unblock_app_files() -> None:
    """Windows: 인터넷에서 받은 zip 을 그냥 풀면 파일마다 '인터넷에서 받음' 표시(Zone.Identifier)가 붙고,
    .NET 은 그런 DLL(pythonnet 의 Python.Runtime.dll)을 거부해 창이 뜨지 않는다
    ('Failed to resolve Python.Runtime.Loader.Initialize'). 앱 폴더 DLL 의 표시를 지운다.
    (StillPlus.exe.config 의 loadFromRemoteSources 와 둘 다 둔다 — 어느 하나가 막혀도 뜨게)"""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return
    import os
    for p in Path(sys.executable).resolve().parent.rglob("*.dll"):
        try:
            os.remove(str(p) + ":Zone.Identifier")
        except OSError:
            pass


def _selftest() -> int:
    """빌드 직후 점검용 (build_web.bat): 핵심 모듈 · 이미지 형식 · ExifTool · 서버 응답을 확인하고 끝낸다. 0 = 정상."""
    try:
        import urllib.request

        import webview  # noqa: F401
        from PIL import features
        from ..core import curves, imaging  # noqa: F401
        from ..edition import PRO_ENABLED
        if PRO_ENABLED:   # 업로드 부품은 Pro 판에만 들어간다
            import keyring  # noqa: F401
            import requests  # noqa: F401
            from ..pro import naver_cafe  # noqa: F401
        from ..core.exiftool import ExifTool, find_exiftool
        if not all(features.check(x) for x in ("jpg", "webp")):
            return 3
        if sys.platform == "win32":     # Windows 창 부품(.NET · pythonnet) — 빌드한 exe 에서 실제로 불러와 봄
            try:
                import clr  # noqa: F401
                from webview.platforms import winforms  # noqa: F401
            except Exception:  # noqa: BLE001
                return 8
        from ..core.updates import ssl_context
        if not ssl_context().cert_store_stats().get("x509_ca"):   # 업데이트 확인(https)에 쓸 인증서가 없음
            return 7
        if find_exiftool():
            et = ExifTool()
            ok = bool(et.version())
            et.close()
            if not ok:
                return 5
        backend = Backend(exiftool=False)
        srv, url, _ = make_server(backend)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            body = urllib.request.urlopen(url, timeout=5).read()  # noqa: S310 - 내 PC 안 주소
            js = urllib.request.urlopen(url.split("?")[0] + "static/js/core.js", timeout=5).read()  # noqa: S310
        finally:
            srv.shutdown()
        return 0 if b"Still+" in body and js else 6
    except Exception:  # noqa: BLE001
        return 4


def _log_path() -> Path:
    """실행 기록 파일: exe 옆(빌드 판) 또는 프로젝트 폴더(소스 실행)의 stillplus.log."""
    if getattr(sys, "frozen", False):
        if sys.platform == "darwin":   # .app 안은 쓰기 막힐 수 있음 → ~/Library/Logs/StillPlus
            d = Path.home() / "Library" / "Logs" / "StillPlus"
            d.mkdir(parents=True, exist_ok=True)
            return d / "stillplus.log"
        return Path(sys.executable).resolve().parent / "stillplus.log"
    return Path(__file__).resolve().parents[2] / "stillplus.log"


def _setup_log():
    import logging
    import platform
    try:
        h = logging.FileHandler(_log_path(), mode="w", encoding="utf-8")
    except OSError:
        return logging.getLogger("seoulstill")
    h.setFormatter(logging.Formatter("%(asctime)s %(name)s %(levelname)s %(message)s"))
    root = logging.getLogger()
    root.addHandler(h)
    root.setLevel(logging.INFO)
    log = logging.getLogger("seoulstill")
    try:   # 멈췄을 때 어디서 멈췄는지 기록 (25초 안에 창이 안 뜨면 모든 스레드 위치를 남김)
        import faulthandler
        _setup_log.fh = open(_log_path().with_suffix(".stack.log"), "w", encoding="utf-8")
        faulthandler.enable(_setup_log.fh)
        faulthandler.dump_traceback_later(25, repeat=False, file=_setup_log.fh)
    except Exception:  # noqa: BLE001
        pass
    try:   # .NET 쪽에서 난 오류처럼 파이썬 밖에서 찍히는 메시지도 남게 (stderr → 파일)
        if getattr(sys, "frozen", False) or not sys.stderr or not sys.stderr.isatty():
            import os
            _setup_log.err = open(_log_path().with_suffix(".err.log"), "w", encoding="utf-8")
            os.dup2(_setup_log.err.fileno(), 2)
    except Exception:  # noqa: BLE001
        pass
    log.info("start %s python %s %s frozen=%s", sys.argv, platform.python_version(), platform.platform(),
             getattr(sys, "frozen", False))
    return log


def _error_box(text: str) -> None:
    """창이 뜨기 전에 실패하면 알림 창으로 알려 준다 (Windows · Mac)."""
    print(text, file=sys.stderr, flush=True)
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text[:1500], __app_name__, 0x10)
        except Exception:  # noqa: BLE001
            pass
    elif sys.platform == "darwin":
        try:
            import subprocess
            msg = text[:1200].replace("\\", "\\\\").replace('"', '\\"')
            subprocess.run(["osascript", "-e", f'display alert "{__app_name__}" message "{msg}" as critical'],
                           timeout=120, check=False)  # noqa: S603, S607
        except Exception:  # noqa: BLE001
            pass


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    _unblock_app_files()
    if "--selftest" in argv:
        return _selftest()
    log = _setup_log()
    try:
        return _run(argv, log)
    except Exception:  # noqa: BLE001
        import traceback
        tb = traceback.format_exc()
        log.error("crash\n%s", tb)
        _error_box(f"{__app_name__}를 시작하지 못했어요.\n\n" + tb[-1200:] + f"\n기록: {_log_path()}")
        return 1


def dropped_folder(event: dict) -> str:
    """놓은 것 중 첫 폴더. 사진 파일을 놓았으면 그 파일이 든 폴더. 위치를 모르면 ''."""
    for f in ((event or {}).get("dataTransfer") or {}).get("files") or []:
        path = f.get("pywebviewFullPath")
        if not path:
            continue
        p = Path(path)
        if p.is_dir():
            return str(p)
        if p.is_file():
            return str(p.parent)
    return ""


def _accept_drop(window, log) -> None:
    """창에 끌어다 놓은 폴더 열기 — 실제 위치는 pywebview 의 drop 처리에서만 알 수 있다 (화면 쪽: core.js Drop)."""
    try:
        from webview.dom import DOMEventHandler

        def on_drop(e):
            try:
                path = dropped_folder(e)
                if path:                 # 모르면 화면이 잠시 뒤 [폴더 열기] 안내를 띄운다
                    window.evaluate_js(f"Drop.got({json.dumps(path)})")
            except Exception:  # noqa: BLE001
                log.exception("drop")
        window.dom.document.events.drop += DOMEventHandler(on_drop, True, False)
    except Exception:  # noqa: BLE001 - 끌어다 놓기가 안 돼도 앱은 쓸 수 있다
        log.exception("drop handler")


def _run(argv: list[str], log) -> int:
    browser = "--browser" in argv
    args = [a for a in argv if not a.startswith("-")]
    backend = Backend()
    from .. import i18n
    last = i18n.setting("last_folder")
    try:
        if args and Path(args[0]).is_dir():
            backend.api_open({"path": args[0]})
        elif last and i18n.setting("reopen_last", True) and Path(last).is_dir():
            backend.api_open({"path": last})
    except Exception:  # noqa: BLE001 - 마지막 폴더를 못 열어도 앱은 연다
        log.exception("open last folder")
    srv, url, _ = make_server(backend)
    log.info("server %s", url.split("?")[0])
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    backend.updates.start()     # 업데이트 확인: 30초 뒤 + 24시간마다 (자동 확인을 켰을 때만)
    try:
        if browser:
            import webbrowser
            webbrowser.open(url)
            print(url, flush=True)
            threading.Event().wait()
        else:
            import webview
            log.info("pywebview %s", getattr(webview, "__version__", "?"))
            _set_app_id()
            backend.window = webview.create_window(_window_title(), url, width=1440, height=900,
                                                   min_size=(1000, 640), background_color="#141517")
            log.info("window created")

            def shown():
                log.info("window shown")
                try:
                    import faulthandler
                    faulthandler.cancel_dump_traceback_later()
                except Exception:  # noqa: BLE001
                    pass
                _set_window_icon(backend.window)
            backend.window.events.shown += shown
            backend.window.events.loaded += lambda: log.info("page loaded")
            backend.window.events.loaded += lambda: _accept_drop(backend.window, log)
            # Windows(WinForms)는 .ico 만 읽는다 — .png 를 주면 창을 만들다 앱이 그대로 꺼진다
            icon = asset("icon.ico") if sys.platform == "win32" else asset("icon.png")
            debug = "--debug" in argv          # 개발자 도구(F12) 열기
            log.info("webview.start")
            try:
                webview.start(icon=str(icon) if icon else None, debug=debug)  # icon: GTK · Qt 판에서 쓰는 아이콘
            except TypeError:  # 예전 pywebview
                webview.start(debug=debug)
            log.info("window closed")
    except KeyboardInterrupt:
        pass
    finally:
        backend.save_adjustments()      # 보정 값은 창을 닫아도 남게
        srv.shutdown()
        if backend.et:
            backend.et.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
