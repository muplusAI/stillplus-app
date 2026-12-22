"""앱 전체 작업 기록: 저장 · 불러오기 · 되돌리기 (단계별), 폴더 바꾸면 그 폴더 기록만."""
import os
import shutil
from datetime import datetime
from pathlib import Path

import pytest

from seoulstill.core import history, rename, sidecar


def test_save_load_roundtrip(tmp_path):
    es = [history.make("rename", "이름 변경 · 2장", [["b", "a"]], datetime(2026, 10, 20, 14, 2)),
          history.make("upload", "카페 업로드 · 필름방 · 2장", ["https://cafe/1"])]
    history.save(tmp_path, es)
    got = history.load(tmp_path)
    assert [(e.kind, e.text, e.data) for e in got] == [(e.kind, e.text, e.data) for e in es]
    assert got[0].time == "10-20 14:02" and got[0].step == 2 and got[1].step == 5
    assert (tmp_path / sidecar.FILENAME).exists()


def test_last_undoable_skips_upload_and_undone():
    a = history.make("export", "내보내기 · 3장", ["x"])
    b = history.make("upload", "업로드", [])
    assert history.last_undoable([a, b]) is a          # 업로드는 기록만 — 그 아래 작업을 되돌림
    a.undone = True
    assert history.last_undoable([a, b]) is None


def test_undo_rename(tmp_path):
    src = tmp_path / "SCAN_001.jpg"
    src.write_bytes(b"1")
    journal = rename.apply_renames([rename.RenamePlan(src, tmp_path / "20260405_01.jpg")])
    e = history.make("rename", "이름 변경 · 1장", history.pairs(journal))
    moved = history.undo(e)
    assert src.exists() and not (tmp_path / "20260405_01.jpg").exists()
    assert moved == {str(tmp_path / "20260405_01.jpg"): str(src)} and e.undone and not e.undoable


def test_undo_export_and_copy_delete_created_files(tmp_path):
    made = [tmp_path / "_web" / "a.jpg", tmp_path / "copy" / "b.jpg"]
    for f in made:
        f.parent.mkdir(exist_ok=True)
        f.write_bytes(b"x")
    history.undo(history.make("export", "내보내기", [str(made[0])]))
    history.undo(history.make("copy", "복사", [[str(made[1]), str(tmp_path / "b.jpg")]]))
    assert not any(f.exists() for f in made)


def test_undo_exif_uses_restore():
    calls = []

    class ET:
        def restore(self, path, old):
            calls.append((path, old))
    e = history.make("exif", "EXIF 쓰기 · 1장", [{"path": "a.jpg", "old": {"Make": "Canon", "Rating": None}}])
    history.undo(e, ET())
    assert calls == [("a.jpg", {"Make": "Canon", "Rating": None})]


@pytest.mark.skipif(__import__("seoulstill.core.exiftool", fromlist=["x"]).find_exiftool() is None, reason="ExifTool 없음")
def test_exif_write_and_undo_real(tmp_path):
    """실제 ExifTool: 원본 백업 없이도 쓰기 전 태그로 정확히 되돌아온다."""
    from PIL import Image
    from seoulstill.core.exiftool import ExifTool
    p = tmp_path / "a.jpg"
    Image.new("RGB", (32, 24)).save(p)
    et = ExifTool()
    et.write([p], {"Make": "Canon", "XPTitle": "옛 제목"}, backup=False)
    tags = {"Make": "Nikon", "Model": "FM2", "XPTitle": "봄 산책", "Rating": 4, "FNumber": 8.0}
    old = et.read_values([p], list(tags))[str(p)]
    et.write([p], tags, backup=False)
    history.undo(history.make("exif", "EXIF", [{"path": str(p), "old": old}]), et)
    after = et.read([p])[0]
    assert after.get("Make") == "Canon" and after.get("XPTitle") == "옛 제목"
    assert "Model" not in after and "Rating" not in after and "FNumber" not in after
    assert not (tmp_path / "_original").exists()


def test_title_detail_count_roundtrip_and_old_records(tmp_path):
    """새 기록은 제목 · 설명 · 장수를 따로 저장하고, 예전 기록(text 만)도 그대로 읽힌다."""
    new = history.make("move", "폴더 이동 · 15장", [["b", "a"]], title="폴더 이동",
                       detail="D:\\Scan → D:\\Film", count=15)
    history.save(tmp_path, [new])
    sidecar.set_key(tmp_path, "history", sidecar.read_doc(tmp_path)["history"] +
                    [{"kind": "export", "text": "내보내기 · 3장", "data": ["x"], "at": "2026-10-20T14:02:11"}])
    got = history.load(tmp_path)
    assert (got[0].title, got[0].detail, got[0].count) == ("폴더 이동", "D:\\Scan → D:\\Film", 15)
    assert (got[1].title, got[1].detail, got[1].count) == ("", "", 0) and got[1].text == "내보내기 · 3장"
