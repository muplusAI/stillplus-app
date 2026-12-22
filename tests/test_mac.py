"""Mac 판에서만 타는 길 — 다른 OS 에서도 흉내 내서 확인한다."""
import sys
from pathlib import Path

import pytest

from seoulstill.core import exiftool
from seoulstill.web import api_tools, base


@pytest.mark.skipif(sys.platform == "win32", reason="Mac · Linux 전용 길")
def test_perl_script_runs_with_perl(tmp_path):
    script = tmp_path / "exiftool"
    script.write_text("#!/usr/bin/perl -w\nprint 1;\n", encoding="utf-8")
    cmd = exiftool.command(str(script))
    assert len(cmd) == 2 and cmd[0].endswith("perl") and cmd[1] == str(script)
    binary = tmp_path / "exiftool-bin"
    binary.write_bytes(b"\xcf\xfa\xed\xfe")
    assert exiftool.command(str(binary)) == [str(binary)]


def test_find_exiftool_skips_folder(monkeypatch, tmp_path):
    """Mac 은 vendor/exiftool/ 이 폴더(펄 배포판) — 폴더를 실행 파일로 착각하면 안 된다."""
    name = "exiftool.exe" if sys.platform == "win32" else "exiftool"
    (tmp_path / "vendor" / "exiftool").mkdir(parents=True)
    monkeypatch.setattr(exiftool, "PROJECT_ROOT", tmp_path)
    monkeypatch.delenv("STILLPLUS_EXIFTOOL", raising=False)
    monkeypatch.delenv("SEOULSTILL_EXIFTOOL", raising=False)   # legacy
    monkeypatch.setattr(exiftool.shutil, "which", lambda *_: None)
    assert exiftool.find_exiftool() is None or not Path(exiftool.find_exiftool()).is_dir()
    script = tmp_path / "vendor" / "exiftool" / name
    script.write_text("#!/usr/bin/perl\n", encoding="utf-8")
    assert exiftool.find_exiftool() == str(script)


def _fake_mac_app(monkeypatch, tmp_path):
    exe = tmp_path / "StillPlus.app" / "Contents" / "MacOS" / "StillPlus"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    return exe


def test_mac_bundle_paths(monkeypatch, tmp_path):
    _fake_mac_app(monkeypatch, tmp_path)
    app = tmp_path / "StillPlus.app"
    assert base._mac_app_bundle() == app
    assert api_tools._bundle_path("EULA.txt", "EULA.md") == app / "Contents" / "Resources" / "EULA.txt"


def test_not_mac_bundle(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "win32")
    assert base._mac_app_bundle() is None
