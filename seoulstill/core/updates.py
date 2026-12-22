"""업데이트 확인 (메모+ 와 같은 '방식 A': 알려 주기만, 설치는 사용자).

공개 저장소 GitHub Pages 의 update.json 하나를 읽어 지금 버전과 비교한다.
- 보내는 것은 https GET 하나뿐 (User-Agent "StillPlus/버전"). 사진 · 폴더 · PC 이름은 보내지 않는다.
- 켜고 30초 뒤 + 24시간마다 (자동 확인을 켰을 때), 10초 제한. 자동 확인 실패는 조용히, [지금 확인] 실패만 알린다.
- update.json 형식 (schema 1, 메모+ 와 같음):
    {"schema": 1,
     "latest": {"version": "0.4.1", "date": "2026-12-20", "notes": {"ko": "…", "en": "…"},
                "page": "https://github.com/muplusAI/stillplus-releases/releases/tag/v0.4.1",
                "downloads": {"win-zip": {"url": "…", "sha256": "…"}, "mac-arm64": {…}}},
     "minimumVersion": null, "movedTo": null}
  minimumVersion 보다 낮으면 '꼭 업데이트', movedTo 가 있으면 다음부터 그 주소 (1.0 때 회사 홈페이지로 옮길 때).
- 설정(settings.json): update_auto · update_last · update_skipped · update_notified · update_url
"""
from __future__ import annotations

import json
import platform
import re
import ssl
import sys
import threading
import time
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .. import i18n

DEFAULT_URL = "https://muplusai.github.io/stillplus-releases/update.json"
FIRST_DELAY = 30            # 켜고 처음 확인까지 (초)
EVERY = timedelta(hours=24)
TIMEOUT = 10


# ---------------------------------------------------------------- 버전 비교
def parse_version(v: str | None) -> tuple[int, ...]:
    """'0.4.1' → (0, 4, 1). 숫자가 아닌 꼬리('-beta')는 무시."""
    nums = re.findall(r"\d+", (v or "").split("-")[0].split("+")[0])
    return tuple(int(n) for n in nums[:4])


def compare(a: str | None, b: str | None) -> int:
    """a 가 b 보다 새로우면 1, 같으면 0, 낮으면 -1. 빈 값은 가장 낮게 본다."""
    x, y = parse_version(a), parse_version(b)
    n = max(len(x), len(y))
    x, y = x + (0,) * (n - len(x)), y + (0,) * (n - len(y))
    return (x > y) - (x < y)


# ---------------------------------------------------------------- update.json
@dataclass
class Release:
    version: str
    date: str = ""
    notes: dict = field(default_factory=dict)
    page: str = ""
    downloads: dict = field(default_factory=dict)

    def notes_for(self, lang: str) -> str:
        return str(self.notes.get(lang) or self.notes.get("ko") or self.notes.get("en") or "")


@dataclass
class Feed:
    latest: Release
    minimum: str | None = None
    moved_to: str | None = None


def parse_feed(data: dict) -> Feed:
    if not isinstance(data, dict) or data.get("schema") != 1 or not isinstance(data.get("latest"), dict):
        raise ValueError("schema")
    lt = data["latest"]
    ver = str(lt.get("version") or "")
    if not parse_version(ver):
        raise ValueError("version")
    downloads = {k: v for k, v in (lt.get("downloads") or {}).items()
                 if isinstance(v, dict) and str(v.get("url", "")).startswith("https://")}
    page = str(lt.get("page") or "")
    return Feed(Release(ver, str(lt.get("date") or ""), dict(lt.get("notes") or {}),
                        page if page.startswith("https://") else "", downloads),
                data.get("minimumVersion") or None, data.get("movedTo") or None)


def platform_key() -> str:
    """이 PC 에 맞는 내려받기 항목 이름."""
    if sys.platform == "win32":
        return "win-zip"              # 설치 파일(win-setup)이 생기면 설치판은 win-setup
    if sys.platform == "darwin":
        return "mac-arm64" if platform.machine() == "arm64" else "mac-x64"
    return ""


def download_url(rel: Release, key: str | None = None) -> str:
    d = rel.downloads.get(key if key is not None else platform_key())
    return d["url"] if d else rel.page


def ssl_context() -> ssl.SSLContext:
    """빌드한 Mac 앱은 파이썬 자체 인증서 목록이 비어 있을 수 있어 certifi 가 있으면 함께 쓴다."""
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except Exception:  # noqa: BLE001 - Windows 는 시스템 인증서로 충분
        pass
    return ctx


def fetch(url: str) -> dict:
    from .. import __version__
    req = urllib.request.Request(url, headers={"User-Agent": f"StillPlus/{__version__}", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=ssl_context()) as r:  # noqa: S310 - https 만
        return json.loads(r.read(512_000).decode("utf-8"))


# ---------------------------------------------------------------- 확인
class Checker:
    """상태: unknown · checking · uptodate · available · failed"""

    def __init__(self, current: str | None = None, fetcher=fetch, settings=None):
        from .. import __version__
        self.current = current or __version__
        self.fetcher = fetcher
        self.get = settings.get if settings is not None else i18n.setting
        self.put = settings.__setitem__ if settings is not None else i18n.set_setting
        self.state = "unknown"
        self.available: Release | None = None
        self.required = False
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    # 설정
    @property
    def auto(self) -> bool:
        return bool(self.get("update_auto", True))

    def set_auto(self, on: bool) -> None:
        self.put("update_auto", bool(on))

    @property
    def url(self) -> str:
        u = str(self.get("update_url", "") or "")
        return u if u.startswith("https://") else DEFAULT_URL

    @property
    def last_check(self) -> datetime | None:
        try:
            return datetime.fromisoformat(str(self.get("update_last", "") or ""))
        except ValueError:
            return None

    # 확인
    def check(self, manual: bool = False) -> str:
        if not self._lock.acquire(blocking=False):
            return self.state                     # 이미 확인 중
        before = self.state
        self.state = "checking"
        try:
            feed = parse_feed(self.fetcher(self.url))
            if feed.moved_to and str(feed.moved_to).startswith("https://") and feed.moved_to != self.url:
                self.put("update_url", feed.moved_to)
            self.put("update_last", datetime.now().isoformat(timespec="seconds"))
            self.required = bool(feed.minimum) and compare(self.current, feed.minimum) < 0
            newer = compare(feed.latest.version, self.current) > 0
            skipped = not self.required and feed.latest.version == self.get("update_skipped", "")
            self.available = feed.latest if newer and not skipped else None
            self.state = "available" if self.available else "uptodate"
        except Exception:  # noqa: BLE001 - 인터넷 없음 · 형식 틀림 · 시간 초과
            self.state = "failed" if manual else ("unknown" if before == "checking" else before)
        finally:
            self._lock.release()
        return self.state

    def skip(self) -> None:
        if self.available and not self.required:
            self.put("update_skipped", self.available.version)
            self.available = None
            self.state = "uptodate"

    def notified_once(self) -> bool:
        """이 버전을 처음 알리는 것이면 True (버전마다 한 번만 알림 표시)."""
        if not self.available or self.get("update_notified", "") == self.available.version:
            return False
        self.put("update_notified", self.available.version)
        return True

    def due(self, now: datetime | None = None) -> bool:
        last = self.last_check
        return self.auto and (last is None or (now or datetime.now()) - last >= EVERY)

    def start(self) -> None:
        """뒤에서: 30초 뒤 한 번(자동 확인이 켜져 있으면), 그다음 1시간마다 24시간 지났는지 보고 확인."""
        if self._thread:
            return

        def loop():
            time.sleep(FIRST_DELAY)
            if self.auto:
                self.check()
            while True:
                time.sleep(3600)
                if self.due():
                    self.check()
        self._thread = threading.Thread(target=loop, name="update-check", daemon=True)
        self._thread.start()

    def to_json(self, lang: str = "ko") -> dict:
        from .. import __version__
        a = self.available
        last = self.last_check
        return {"state": self.state, "auto": self.auto, "version": self.current or __version__,
                "last": last.isoformat(timespec="minutes") if last else "", "required": self.required,
                "available": {"version": a.version, "date": a.date, "notes": a.notes_for(lang),
                              "page": a.page, "download": download_url(a)} if a else None}
