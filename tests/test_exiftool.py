"""ExifTool 상시 실행(-stay_open): 결과가 한 번씩 띄울 때와 같고, 오류 · 중간 종료에도 이어서 동작."""
from pathlib import Path

import pytest

from seoulstill.core.exiftool import ExifTool, find_exiftool

pytestmark = pytest.mark.skipif(find_exiftool() is None, reason="ExifTool 없음")


@pytest.fixture
def jpgs(tmp_path):
    from PIL import Image
    out = []
    for i in range(3):
        p = tmp_path / f"한글 이름_{i}.jpg"
        Image.new("RGB", (40, 30)).save(p)
        out.append(p)
    return out


def test_session_reused_and_matches_one_shot(jpgs):
    et = ExifTool()
    et.write([jpgs[0]], {"XPTitle": "봄 산책", "Rating": 4}, backup=False)
    proc = et._session.proc
    et.write([jpgs[1]], {"XPTitle": "서울숲", "Rating": 2}, backup=False)
    assert et._session.proc is proc                      # 같은 ExifTool을 계속 씀
    once = ExifTool(stay_open=False).read(jpgs[:2])
    kept = et.read(jpgs[:2])
    pick = lambda rows: [(r.get("XPTitle"), r.get("Rating")) for r in rows]
    assert pick(kept) == pick(once) == [("봄 산책", 4), ("서울숲", 2)]
    et.close()
    assert et._session is None


def test_error_is_reported_and_session_survives(jpgs, tmp_path):
    et = ExifTool()
    with pytest.raises(RuntimeError):
        et.write([tmp_path / "없는파일.jpg"], {"XPTitle": "x"}, backup=False)
    et.write([jpgs[2]], {"XPTitle": "다음 것은 됨"}, backup=False)  # 오류 뒤에도 계속 동작
    assert et.read([jpgs[2]])[0]["XPTitle"] == "다음 것은 됨"
    et.close()


def test_restarts_if_exiftool_dies(jpgs):
    et = ExifTool()
    et.version()
    et._session.proc.kill()
    et._session.proc.wait()
    assert et.version()                                  # 다시 띄워서 이어감
    et.close()
