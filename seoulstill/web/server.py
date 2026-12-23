"""웹 화면용 파이썬 서버.

화면(HTML/CSS/JS)은 static/ 에 있고, 이 서버는 내 PC 안(127.0.0.1)에서만 열린다.
실행할 때마다 바뀌는 토큰이 없으면 어떤 요청도 받지 않는다 (다른 웹페이지가 몰래 부르지 못하게).

  GET  /?t=토큰                화면
  GET  /static/...             화면 파일
  GET  /thumb/<번호>?t=..&w=    사진 썸네일 JPEG
  GET  /fthumb/<키>?t=..&w=     등록한 파일(업로드 목록 등) 썸네일
  GET  /preview/<번호>?t=..     3단계 보정용 미리보기 원본 (긴 변 1600)
  GET  /full/<번호>?t=..        원본 크기 JPEG (크게 보기에서 100%)
  GET  /adjusted/<번호>?t=..    보정을 적용한 미리보기 (4단계)
  GET  /neg/<src|after>?t=..    네거 변환 미리보기
  POST /api/<이름>              JSON 요청 · 응답 (헤더 X-Token)

핵심 기능은 기존 seoulstill.core 를 그대로 쓴다. 단계별 API 는 api_*.py 에 있다.
나중에 Tauri로 옮길 때는 이 폴더(web/*.py)가 하는 일만 Rust로 바꾸면 된다.
"""
from __future__ import annotations

import json
import mimetypes
import re
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .api_edit import EditApi
from .api_exif import ExifApi, frame_json, parse_when  # noqa: F401 - 예전 이름 그대로 쓸 수 있게
from .api_export import ExportApi
from .api_files import FilesApi
from .api_tools import ToolsApi
from .base import Core
from ..edition import PRO_API_PREFIXES, PRO_AVAILABLE, PRO_ENABLED
from ..i18n import tr

STATIC = Path(__file__).resolve().parent / "static"
mimetypes.add_type("font/woff2", ".woff2")   # Windows 에는 woff2 형식이 등록 안 된 경우가 있다


if PRO_AVAILABLE:
    from ..pro.web import ProApi
    PRO_STATIC = Path(__file__).resolve().parents[1] / "pro" / "static"
else:                                  # 공개 저장소 · 무료판 빌드: Pro 폴더가 없다
    class ProApi:                      # noqa: D101
        pass
    PRO_STATIC = None
PRO_SCRIPTS = ("step5.js", "negative.js", "memo.js")


def index_html() -> bytes:
    """index.html — Pro 가 있으면 Pro 화면 스크립트를 끼워 넣는다 (<!--PRO_SCRIPTS--> 자리)."""
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    tags = "".join(f'<script src="/static/pro/{n}"></script>\n' for n in PRO_SCRIPTS
                   if PRO_STATIC and (PRO_STATIC / n).is_file())
    return html.replace("<!--PRO_SCRIPTS-->", tags).encode("utf-8")


class Backend(ProApi, ExifApi, FilesApi, EditApi, ExportApi, ToolsApi, Core):
    """화면이 부르는 모든 api_* 를 한데 모은 것."""


def make_server(backend: Backend, port: int = 0):
    token = secrets.token_urlsafe(24)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):  # 콘솔 조용히
            pass

        def _send(self, code: int, body: bytes, ctype: str, cache: bool = False):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "max-age=3600" if cache else "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _ok_token(self, q) -> bool:
            return secrets.compare_digest(self.headers.get("X-Token") or q.get("t", [""])[0], token)

        def do_GET(self):  # noqa: N802
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path in ("/", "/index.html"):
                if not self._ok_token(q):
                    return self._send(403, b"forbidden", "text/plain")
                return self._send(200, index_html(), "text/html; charset=utf-8")
            if u.path == "/static/icon.png":          # 앱 아이콘은 assets 에 하나만 둔다
                from ..resources import asset
                icon = asset("icon.png")
                return self._send(200, icon.read_bytes() if icon else b"", "image/png", cache=True)
            if u.path.startswith("/static/"):
                base = STATIC
                rel = u.path[len("/static/"):]
                if rel.startswith("pro/"):          # Pro 화면 스크립트 (seoulstill/pro/static)
                    if not PRO_STATIC:
                        return self._send(404, b"", "text/plain")
                    base, rel = PRO_STATIC, rel[len("pro/"):]
                f = (base / rel).resolve()
                if base.resolve() not in f.parents or not f.is_file():
                    return self._send(404, b"", "text/plain")
                ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                if f.suffix == ".js":
                    ctype = "text/javascript"
                if ctype.startswith("text/") or ctype.endswith("json"):
                    ctype += "; charset=utf-8"
                return self._send(200, f.read_bytes(), ctype)
            if not self._ok_token(q):
                return self._send(403, b"", "text/plain")
            w = max(48, min(2400, int((q.get("w") or ["360"])[0] or 360)))
            try:
                if m := re.fullmatch(r"/thumb/(\d+)", u.path):
                    return self._send(200, backend.thumb(int(m.group(1)), w), "image/jpeg", cache=True)
                if m := re.fullmatch(r"/fthumb/([0-9a-f]+)", u.path):
                    return self._send(200, backend.file_thumb(m.group(1), w), "image/jpeg", cache=True)
                if m := re.fullmatch(r"/preview/(\d+)", u.path):
                    return self._send(200, backend.preview_bytes(int(m.group(1))), "image/jpeg", cache=True)
                if m := re.fullmatch(r"/full/(\d+)", u.path):
                    return self._send(200, backend.full_bytes(int(m.group(1))), "image/jpeg", cache=True)
                if m := re.fullmatch(r"/adjusted/(\d+)", u.path):
                    return self._send(200, backend.adjusted_bytes(int(m.group(1))), "image/jpeg")
                if PRO_ENABLED and (m := re.fullmatch(r"/neg/(src|after)", u.path)):
                    return self._send(200, backend.neg_image(m.group(1)), "image/jpeg")
            except Exception:  # noqa: BLE001
                return self._send(404, b"", "text/plain")
            self._send(404, b"", "text/plain")

        def do_POST(self):  # noqa: N802
            u = urlparse(self.path)
            if not self._ok_token({}):
                return self._send(403, b"{}", "application/json")
            name = u.path.removeprefix("/api/")
            fn = getattr(backend, "api_" + name, None) if re.fullmatch(r"[a-z_]+", name) else None
            if fn is not None and not PRO_ENABLED and name.startswith(PRO_API_PREFIXES):
                fn = None                       # 무료판(PRO_ENABLED=False): Pro 기능은 닫아 둔다 (seoulstill/edition.py)
            if fn is None:
                body = json.dumps({"error": tr("이 버전에는 없는 기능이에요")}, ensure_ascii=False).encode("utf-8")
                return self._send(404, body, "application/json; charset=utf-8")
            try:
                n = int(self.headers.get("Content-Length") or 0)
                req = json.loads(self.rfile.read(n) or b"{}")
                res = fn(req)
                code = 200
            except Exception as e:  # noqa: BLE001
                res, code = {"error": str(e) or e.__class__.__name__}, 500
            self._send(code, json.dumps(res, ensure_ascii=False, default=str).encode("utf-8"),
                       "application/json; charset=utf-8")

    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.daemon_threads = True
    url = f"http://127.0.0.1:{srv.server_address[1]}/?t={token}"
    return srv, url, token
