"""업데이트 확인 (core/updates.py) — 인터넷 없이 가짜 update.json 으로."""
import pytest

from seoulstill.core import updates as up

URL_PAGE = "https://github.com/muplusAI/stillplus-releases/releases/tag/v0.5.0"


def feed(version="0.5.0", minimum=None, moved=None, schema=1):
    return {"schema": schema, "minimumVersion": minimum, "movedTo": moved,
            "latest": {"version": version, "date": "2026-12-20", "page": URL_PAGE,
                       "notes": {"ko": "• 새 기능", "en": "• New"},
                       "downloads": {"win-zip": {"url": "https://example.com/StillPlus-win.zip", "sha256": "ab"},
                                     "mac-arm64": {"url": "https://example.com/StillPlus-mac.dmg", "sha256": "cd"},
                                     "bad": {"url": "http://example.com/x"}}}}


def make(current="0.4.0", data=None, fail=False):
    store = {}

    def fetcher(url):
        store.setdefault("_urls", []).append(url)
        if fail:
            raise OSError("offline")
        return data if data is not None else feed()
    return up.Checker(current, fetcher, store), store


def test_compare():
    assert up.compare("0.4.1", "0.4.0") == 1 and up.compare("0.4", "0.4.0") == 0
    assert up.compare("0.10.0", "0.9.9") == 1 and up.compare("1.0.0-beta", "1.0.0") == 0
    assert up.compare("0.4.0", None) == 1 and up.compare(None, "0.1") == -1


def test_new_version_found():
    c, store = make()
    assert c.check() == "available" and c.available.version == "0.5.0"
    assert store["update_last"] and store["_urls"] == [up.DEFAULT_URL]
    j = c.to_json("en")
    assert j["available"]["notes"] == "• New" and j["available"]["download"].startswith("https://")
    assert "bad" not in c.available.downloads                       # http 주소는 버림
    assert c.notified_once() and not c.notified_once()             # 버전마다 한 번만 알림


def test_up_to_date_and_skip():
    c, _ = make("0.5.0")
    assert c.check() == "uptodate" and c.available is None
    c, store = make("0.4.0")
    c.check()
    c.skip()
    assert store["update_skipped"] == "0.5.0" and c.state == "uptodate"
    assert c.check() == "uptodate"                                  # 건너뛴 버전은 다시 안 알림
    c.fetcher = lambda url: feed("0.5.1")
    assert c.check() == "available"                                 # 더 새 버전은 알림


def test_required_cannot_skip():
    c, store = make("0.3.0", feed("0.5.0", minimum="0.4.0"))
    store["update_skipped"] = "0.5.0"
    assert c.check() == "available" and c.required
    c.skip()
    assert c.available is not None                                  # 꼭 업데이트는 건너뛸 수 없음


def test_moved_to():
    c, store = make(data=feed(moved="https://muplus.co.kr/stillplus/update.json"))
    c.check()
    assert c.url == "https://muplus.co.kr/stillplus/update.json"
    c2, store2 = make(data=feed(moved="http://insecure.example/update.json"))
    c2.check()
    assert c2.url == up.DEFAULT_URL                                 # https 가 아니면 따르지 않음


def test_failures():
    c, _ = make(fail=True)
    assert c.check(manual=False) == "unknown"                       # 자동 확인 실패는 조용히
    assert c.check(manual=True) == "failed"
    for bad in ({"schema": 2, "latest": {"version": "1"}}, {"schema": 1}, {"schema": 1, "latest": {"version": "x"}}):
        c, _ = make(data=bad)
        assert c.check(manual=True) == "failed"


def test_auto_and_due():
    from datetime import datetime, timedelta
    c, store = make()
    assert c.auto and c.due()
    c.set_auto(False)
    assert store["update_auto"] is False and not c.due()
    c.set_auto(True)
    store["update_last"] = datetime.now().isoformat()
    assert not c.due()
    assert c.due(datetime.now() + timedelta(hours=25))


def test_download_key():
    rel = up.parse_feed(feed()).latest
    assert up.download_url(rel, "mac-arm64").endswith(".dmg")
    assert up.download_url(rel, "win-setup") == URL_PAGE            # 없는 항목이면 릴리스 페이지


@pytest.mark.parametrize("platform_name,machine,key", [("win32", "AMD64", "win-zip"), ("darwin", "arm64", "mac-arm64"),
                                                         ("darwin", "x86_64", "mac-x64")])
def test_platform_key(monkeypatch, platform_name, machine, key):
    monkeypatch.setattr(up.sys, "platform", platform_name)
    monkeypatch.setattr(up.platform, "machine", lambda: machine)
    assert up.platform_key() == key


def test_ssl_context_has_certs():
    assert up.ssl_context().cert_store_stats().get("x509_ca", 0) > 0


def test_api(monkeypatch, tmp_path):
    from seoulstill.web.server import Backend
    be = Backend(exiftool=False)
    store = {}
    be.updates = up.Checker("0.4.0", lambda url: feed(), store)
    assert be.api_update_state(None)["state"] == "unknown"
    j = be.api_update_check(None)
    assert j["state"] == "available" and j["available"]["version"] == "0.5.0"
    assert be.api_update_state(None)["first"] is True and be.api_update_state(None)["first"] is False
    assert be.api_update_auto({"on": False})["auto"] is False
    assert be.api_update_skip(None)["state"] == "uptodate"


def test_make_update_json(tmp_path):
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("mk", Path(__file__).resolve().parents[1] / "tools" / "make_update_json.py")
    mk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mk)
    (tmp_path / "StillPlus-9.9.9-win-x64.zip").write_bytes(b"win")
    (tmp_path / "StillPlus-9.9.9-mac-arm64.dmg").write_bytes(b"mac")
    (tmp_path / "StillPlus-9.9.8-win-x64.zip").write_bytes(b"old")      # 다른 버전은 빼야 함
    assert mk.main(["--dir", str(tmp_path), "--version", "9.9.9", "--minimum", "9.0.0"]) == 0
    import json
    data = json.loads((tmp_path / "update.json").read_text(encoding="utf-8"))
    feed = up.parse_feed(data)                                          # 앱이 그대로 읽을 수 있어야 함
    assert feed.latest.version == "9.9.9" and feed.minimum == "9.0.0"
    assert set(feed.latest.downloads) == {"win-zip", "mac-arm64"}
    assert feed.latest.downloads["win-zip"]["url"].endswith("/v9.9.9/StillPlus-9.9.9-win-x64.zip")
    import hashlib
    assert feed.latest.downloads["mac-arm64"]["sha256"] == hashlib.sha256(b"mac").hexdigest()
