"""0.6.0 — 넣은 값 저장 · 롤 값 채우기 · 쓰기 전 확인 · 여러 장 보정 · 내보내기 설정 기억."""
import shutil
import threading

import pytest
from PIL import Image

from seoulstill.core import sidecar
from seoulstill.core.imaging import Adjust
from seoulstill.core.library import scan_folder
from seoulstill.core.presets import PresetStore
from seoulstill.web.__main__ import dropped_folder
from seoulstill.web.server import Backend

ROLL = {"camera": "Leica M6", "lens": "", "film": "Kodak Portra 400", "iso": "400", "date": "2026-04-05",
        "title": "봄", "subject": "", "rating": None}


@pytest.fixture()
def fresh(tmp_path, roll, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "cfg"))
    made = []

    def make(et=False):
        b = Backend(presets=PresetStore(tmp_path / "presets.json"), exiftool=et)
        made.append(b)
        return b
    yield make
    for b in made:
        if b.et:
            b.et.close()


def wait(b, name):
    for _ in range(400):
        if b.jobs[name].done:
            return b.jobs[name]
        threading.Event().wait(0.05)
    raise AssertionError("timeout")


def test_new_folder_is_not_guessed(fresh, roll):
    r = fresh().api_open({"path": str(roll)})["roll"]
    assert not any(r[k] for k in ("camera", "lens", "film", "iso", "date", "title")) and r["rating"] is None
    assert not (roll / sidecar.FILENAME).exists()          # 열기만 해서는 파일을 만들지 않음


def test_unwritten_values_survive_reopen(fresh, roll):
    b = fresh()
    b.api_open({"path": str(roll)})
    b.api_roll({"roll": ROLL, "save": True})
    b.api_set({"rows": [1], "key": "title", "val": "벚꽃"})
    b.api_set({"rows": [1], "key": "when", "val": "2026-04-06 09:30"})
    b.api_set({"rows": [0], "key": "rating", "val": 4})
    b.api_exclude({"rows": [2]})
    st = b.api_open({"path": str(roll)})                    # 같은 앱에서 바로 다시 열기 (미뤄 둔 저장도 먼저)
    b2 = fresh()
    for s in (st, b2.api_open({"path": str(roll)})):
        assert s["roll"]["camera"] == "Leica M6" and s["roll"]["date"] == "2026-04-05"
        assert s["photos"][1]["frame"]["title"] == "벚꽃" and s["photos"][1]["frame"]["when"] == "2026-04-06 09:30"
        assert s["photos"][0]["frame"]["rating"] == 4 and s["photos"][2]["ex"]
    j = b2.api_files_plan({"tokens": ["date", "title"], "sep": "-", "org": {"on": False}})
    assert j["rows"][1]["dst"].startswith("20260406-벚꽃") and j["scandate"] == 0


def test_paste_cells(fresh, roll):
    b = fresh()
    b.api_open({"path": str(roll)})
    r = b.api_set_cells({"cells": [[0, "f", "2.8"], [0, "s", "1/125"], [1, "rating", "9"], [1, "when", "어제"], [2, "rating", "3"], [9, "f", "8"]]})
    assert r["bad"] == 2 and [x["i"] for x in r["rows"]] == [0, 2]
    assert r["rows"][0]["frame"]["f"] == "2.8" and r["rows"][1]["frame"]["rating"] == 3


def test_values_follow_rename_and_keep_other_rolls(fresh, roll, tmp_path):
    out = tmp_path / "out"
    d = out / "2026" / "04"
    d.mkdir(parents=True)
    shutil.copy(roll / "scan_001.jpg", d / "other.jpg")
    other = scan_folder(d)
    other[0].adjust = Adjust(temperature=9)
    sidecar.save(other)
    b = fresh()
    b.api_open({"path": str(roll)})
    b.api_roll({"roll": ROLL, "save": True})
    b.api_set({"rows": [1], "key": "memo", "val": "빨간 문"})
    b.api_edit_set({"row": 0, "adjust": Adjust(saturation=5).to_dict()})
    r = b.api_files_do({"tokens": ["date", "frame"], "sep": "-", "org": {"on": True, "dest": str(out), "struct": "ym", "basis": "shot"}})
    assert "error" not in r, r
    photos = {p["name"]: p for p in fresh().api_open({"path": str(d)})["photos"]}
    assert photos["20260405-02.jpg"]["frame"]["memo"] == "빨간 문" and photos["20260405-01.jpg"]["edited"]
    assert photos["other.jpg"]["edited"]                   # 같은 폴더에 있던 다른 롤의 보정도 그대로


def test_apply_many_and_restore(fresh, roll):
    b = fresh()
    b.api_open({"path": str(roll)})
    b.api_edit_set({"row": 1, "adjust": Adjust(angle=2.0, temperature=7).to_dict()})
    src = Adjust(saturation=-100, temperature=20, angle=5.0).to_dict()
    r = b.api_edit_apply({"rows": [1, 2], "adjust": src, "parts": ["tone", "color"]})
    a = b.photos[1].adjust
    assert (a.saturation, a.temperature, a.angle) == (-100, 20, 2.0)     # 기울기는 고르지 않아 그대로
    assert b.photos[2].adjust.saturation == -100 and len(r["rows"]) == 2
    b.api_edit_restore({"items": r["undo"]})
    assert b.photos[1].adjust.temperature == 7 and b.photos[2].adjust is None
    b.api_edit_auto_all({"rows": [0, 1, 2], "mode": "rgb"})
    res = wait(b, "auto_all").result
    assert len(res["undo"]) == 3 and b.photos[1].adjust.angle == 2.0 and not res["errors"]
    assert b.adjusted_bytes(2)[:2] == b"\xff\xd8"
    b.api_edit_flush(None)


def test_export_remembers_and_presets(fresh, roll):
    b = fresh()
    b.api_open({"path": str(roll)})
    assert b.api_export_init(None)["last"] is None
    s = {"edge": 2048, "no_up": True, "fmt": "WEBP", "quality": 80, "meta": False, "adjust": True, "suffix": "_x"}
    b.api_export_remember(s)
    b.api_export_preset_save({**s, "name": "내 카페"})
    b.api_export_preset_save({**s, "name": "내 카페", "edge": 1000})
    j = fresh().api_export_init(None)
    assert j["last"] == s and [(m["name"], m["edge"]) for m in j["mine"]] == [("내 카페", 1000)]
    assert b.api_export_preset_remove({"name": "내 카페"})["mine"] == []
    assert b.api_export_summary({**s, "pos": -1})["name"] == "scan_003.jpg"


def test_dropped_folder(roll):
    ev = lambda *p: {"dataTransfer": {"files": [{"name": "x", "pywebviewFullPath": str(x)} for x in p]}}  # noqa: E731
    assert dropped_folder(ev(roll)) == str(roll) and dropped_folder(ev(roll / "scan_001.jpg")) == str(roll)
    assert dropped_folder({"dataTransfer": {"files": [{"name": "x"}]}}) == "" and dropped_folder({}) == ""


# ---------------------------------------------------------------- 실제 ExifTool 로
def _et():
    from seoulstill.core.exiftool import ExifTool, ExifToolNotFound
    try:
        return ExifTool()
    except ExifToolNotFound:
        pytest.skip("ExifTool 없음")


def test_write_reopen_change_date(fresh, roll):
    b = fresh(_et())
    b.api_open({"path": str(roll)})
    b.api_roll({"roll": ROLL, "save": True})
    assert b.api_write_plan({"roll": ROLL})["changes"] == []
    b.api_write({"roll": ROLL})
    assert wait(b, "write").ok == 3
    b.flush_save()
    (roll / sidecar.FILENAME).unlink()                     # 0.5.0 에서 쓴 폴더처럼: 저장한 값 없이 EXIF 만 있음
    b2 = fresh(_et())
    st = b2.api_open({"path": str(roll)})
    assert (st["roll"]["camera"], st["roll"]["film"], st["roll"]["date"], st["roll"]["title"]) == ("Leica M6", "Kodak Portra 400", "2026-04-05", "봄")
    assert [p["st"] for p in st["photos"]] == ["✓"] * 3 and st["photos"][0]["frame"]["title"] == ""
    new = {**st["roll"], "date": "2026-04-10", "title": "여름"}
    assert b2.api_roll({"roll": new})["st"] == ["~"] * 3
    ch = {c["label"]: (c["old"], c["new"], c["n"]) for c in b2.api_write_plan({"roll": new})["changes"]}
    assert ch == {"촬영일": ("2026-04-05", "2026-04-10", 3), "제목": ("봄", "여름", 3)}
    b2.api_write({"roll": new})
    wait(b2, "write")
    assert {str(d["DateTimeOriginal"])[:10] for d in b2.et.read(list(roll.glob("*.jpg")))} == {"2026:04:10"}
    r = b2.api_undo(None)
    assert [p["st"] for p in r["state"]["photos"]] == ["~"] * 3 and r["state"]["roll"]["title"] == "여름"   # 넣은 값은 남음


def test_blank_date_keeps_file_date_and_time(fresh, roll):
    et = _et()
    first = sorted(roll.glob("*.jpg"))[0]
    et.write([first], {"DateTimeOriginal": "2025:01:02 03:04:05"}, backup=False)
    b = fresh(et)
    st = b.api_open({"path": str(roll)})
    assert st["roll"]["date"] == "" and st["photos"][0]["xdate"] == "2025-01-02"      # 일부만 날짜가 있으면 비워 둠
    b.api_write({"roll": {**ROLL, "date": ""}})
    wait(b, "write")
    assert b.et.read([first])[0]["DateTimeOriginal"] == "2025:01:02 03:04:05"
    b.api_write({"roll": {**ROLL, "date": "2025-01-02"}})
    wait(b, "write")
    assert b.et.read([first])[0]["DateTimeOriginal"] == "2025:01:02 03:04:05"         # 같은 날이면 시각도 지킴
    assert Image.open(first).size == (600, 400)


# ---------------------------------------------------------------- 사진 정보 보기 · 최근 장비 · 크게 보기
def _find(j, label):
    return next(r for g in j["groups"] for r in g["rows"] if r["label"] == label)


def test_photo_info_shows_file_values_and_pending(fresh, roll):
    b = fresh(_et())
    st = b.api_open({"path": str(roll)})
    j = b.api_photo_info({"rows": []})
    assert not any(st["now"].values()) and j["empty"] and not j["pending"] and _find(j, "카메라")["val"] == ""
    b.api_set({"rows": [0], "key": "f", "val": "2.8"})
    r = b.api_write({"roll": ROLL})
    assert r["recent"]["camera"][0] == "Leica M6" and r["recent"]["film"][0] == "Kodak Portra 400"
    wait(b, "write")
    st = b.api_open({"path": str(roll)})
    assert st["now"]["camera"] == "Leica M6" and st["now"]["film"] == "Kodak Portra 400" and st["now"]["date"] == "2026-04-05"
    j = b.api_photo_info({"rows": []})
    assert _find(j, "카메라")["val"] == "Leica M6" and _find(j, "촬영 일시")["val"] == "2026-04-05 12:00"
    assert _find(j, "조리개")["val"] == "f/2.8 (1장)" and "3장 중 1장" in _find(j, "조리개")["tip"] and not j["pending"]
    b.api_set({"rows": [1], "key": "f", "val": "4"})
    one = b.api_photo_info({"rows": [1]})
    assert one["pending"] == 1 and _find(one, "조리개")["new"] == "f/4" and _find(one, "조리개")["val"] == ""
    assert _find(b.api_photo_info({"rows": [0]}), "해상도")["val"] == "600 × 400"
    b.api_write({"roll": {**ROLL, "lens": "Summicron-M 35mm f/2"}})      # 렌즈를 쓰면 초점거리도 — '35.0 mm' 과 35 는 같은 값
    wait(b, "write")
    j = b.api_open({"path": str(roll)}) and b.api_photo_info({"rows": []})
    assert _find(j, "초점거리")["val"] == "35mm" and not j["pending"]
    b.api_roll({"roll": {**ROLL, "title": ""}, "save": True})
    assert _find(b.api_photo_info({"rows": [0]}), "제목")["new"] == "(지움)"


def test_recent_gear_starts_from_old_kits(fresh, tmp_path):
    from seoulstill.core.models import KitPreset
    b = fresh()
    b.presets.kits.append(KitPreset("산책", "Nikon FM2", "Nikkor 50mm f/1.4 AI-S", "Kodak Ektar 100"))
    assert b.recent_gear()["pairs"]["Nikon FM2"] == "Nikkor 50mm f/1.4 AI-S"
    b._remember_gear({"camera": "Leica M6", "lens": "", "film": "Kodak Portra 400"})
    assert fresh().recent_gear()["camera"] == ["Leica M6", "Nikon FM2"]


def test_full_size_view(fresh, roll):
    import io
    b = fresh()
    Image.new("I;16", (300, 200), 30000).save(roll / "scan_009.tif")
    b.api_open({"path": str(roll)})
    assert Image.open(io.BytesIO(b.full_bytes(0))).size == (600, 400)
    assert Image.open(io.BytesIO(b.full_bytes(3))).size == (300, 200)


def test_camera_name_is_exif_model(fresh, roll):
    """모델 칸 없음 — 이름이 곧 EXIF Model. 0.5 까지 제조사를 빼고 쓴 사진(M6)도 같은 카메라로 알아본다."""
    b = fresh(_et())
    j = b.api_presets_get(None)
    assert [s["attr"] for s in j["specs"]["cameras"]] == ["name", "make", "mount", "format", "serial"]
    assert j["required"]["cameras"] == ["name"] and "model" not in [s["attr"] for s in j["specs"]["lenses"]]
    store = j["store"]
    store["cameras"].append({"name": "내 똑딱이", "make": "", "format": ""})       # 제조사 · 포맷 없이
    b.api_presets_save({"store": store})
    tags = b.api_presets_tags({"kind": "cameras", "item": store["cameras"][-1], "store": store})["tags"]
    assert tags == [["Model", "내 똑딱이"]] and b.presets.camera("내 똑딱이").format == ""
    b.et.write(sorted(roll.glob("*.jpg")), {"Make": "Leica", "Model": "M6", "XPKeywords": "Kodak Portra 400", "ISO": 400}, backup=False)
    st = b.api_open({"path": str(roll)})
    assert st["roll"]["camera"] == "Leica M6" and [p["st"] for p in st["photos"]] == ["✓"] * 3
    assert _find(b.api_photo_info({"rows": []}), "카메라")["val"] == "Leica M6"
    assert b.api_write_plan({"roll": st["roll"]})["changes"] == []
    b.api_write({"roll": st["roll"]})
    wait(b, "write")
    assert b.et.read([roll / "scan_001.jpg"])[0]["Model"] == "Leica M6"
    r = b.api_files_plan({"tokens": ["camera", "frame"], "sep": "-", "org": {"on": False}})
    assert r["rows"][0]["dst"] == "M6-01.jpg"               # 파일명은 전처럼 짧게


def test_lens_needs_only_a_name(fresh):
    from seoulstill.core.models import tag_text
    b = fresh()
    j = b.api_presets_get(None)
    assert [s["attr"] for s in j["specs"]["lenses"]] == ["name", "make", "focal_length", "max_aperture", "mount", "serial"]
    assert j["required"]["lenses"] == ["name"] and "Nikon F" in j["mounts"]
    store = j["store"]
    show = lambda item: dict(b.api_presets_tags({"kind": "lenses", "item": item, "store": store})["tags"])  # noqa: E731
    assert show({"name": "Zoom 35-70"}) == {"LensModel": "Zoom 35-70"}
    assert show(store["lenses"][0])["LensInfo"] == "50mm f/1.4"
    assert tag_text("LensInfo", "28 85 2.8 4") == "28-85mm f/2.8-4" and tag_text("LensInfo", "50 50 0 0") == "50mm"


def test_film_needs_only_a_name(fresh, roll):
    b = fresh(_et())
    j = b.api_presets_get(None)
    assert [s["attr"] for s in j["specs"]["films"]] == ["name", "make", "iso"] and j["required"]["films"] == ["name"]
    store = j["store"]
    store["films"].append({"name": "벌크 필름", "iso": None})
    assert "ISO" not in dict(b.api_presets_tags({"kind": "films", "item": store["films"][-1], "store": store})["tags"])
    b.api_presets_save({"store": store})
    b.api_open({"path": str(roll)})
    for iso, want in (("", None), ("320", 320)):              # 감도를 비워도, 그때그때 넣어도
        r = {**ROLL, "film": "벌크 필름", "iso": iso}
        b.api_write_plan({"roll": r})
        b.api_write({"roll": r})
        job = wait(b, "write")
        ex = b.et.read([roll / "scan_001.jpg"])[0]
        assert job.ok == 3 and ex["XPKeywords"] == "벌크 필름" and ex.get("ISO") == want and ex["UserComment"].startswith("벌크 필름")
    b.flush_save()
    (roll / sidecar.FILENAME).unlink()
    st = b.api_open({"path": str(roll)})
    assert st["roll"]["film"] == "벌크 필름" and st["roll"]["iso"] == "320" and [p["st"] for p in st["photos"]] == ["✓"] * 3


def test_scanner_is_not_a_camera(fresh, roll):
    from seoulstill.core.models import is_scanner
    assert is_scanner({"Make": "FUJIFILM", "Model": "SP-3000"}) and is_scanner({"Make": "EPSON", "Model": "Perfection V600"})
    for make, model in (("Nikon", "Nikon FM2"), ("SEIKO EPSON CORP.", "R-D1"), ("FUJIFILM", "X100V"), ("Leica", "Leica M6")):
        assert not is_scanner({"Make": make, "Model": model})
    b = fresh(_et())
    b.et.write(sorted(roll.glob("*.jpg")), {"Make": "NORITSU KOKI", "Model": "EZ Controller"}, backup=False)
    st = b.api_open({"path": str(roll)})
    assert not any(st["now"].values()) and st["roll"]["camera"] == "" and [p["st"] for p in st["photos"]] == [""] * 3
    j = b.api_photo_info({"rows": [0, 1]})
    assert _find(j, "카메라")["val"] == "" and _find(j, "스캐너")["val"] == "NORITSU KOKI EZ Controller" and j["empty"]
    assert b.api_files_plan({"tokens": ["camera", "frame"], "sep": "-", "org": {"on": False}})["rows"][0]["dst"] == "01.jpg"
    assert b.api_write_plan({"roll": ROLL})["changes"] == []          # 늘 하는 일이라 덮어쓴다고 겁주지 않음
    b.api_roll({"roll": {**ROLL, "camera": "Nikon FM2"}})
    assert _find(b.api_photo_info({"rows": [0]}), "카메라")["new"] == "Nikon FM2"


def test_one_panel_keeps_file_values(fresh, roll):
    """모르는 장비 · 섞인 값은 '그대로 · 값'으로 보이고, 빈칸으로 쓰면 파일의 값이 남는다. 필름 없이 넣은 ISO 도 쓴다."""
    b = fresh(_et())
    fs = sorted(roll.glob("*.jpg"))
    b.et.write(fs, {"Make": "Zorki", "Model": "Zorki 4K", "LensModel": "Jupiter-8"}, backup=False)
    b.et.write(fs[:1], {"XPTitle": "하나"}, backup=False)
    st = b.api_open({"path": str(roll)})
    assert st["now"]["camera"].endswith("Zorki 4K") and st["now"]["lens"] == "Jupiter-8" and st["now"]["title"]
    r = {"camera": "", "lens": "", "film": "", "iso": "200", "date": "", "title": "", "subject": "", "rating": None}
    assert b.api_write_plan({"roll": r})["iso"] == 200
    b.api_write({"roll": r})
    assert wait(b, "write").ok == 3
    ex = b.et.read(fs)
    assert [e.get("Model") for e in ex] == ["Zorki 4K"] * 3 and [e.get("LensModel") for e in ex] == ["Jupiter-8"] * 3
    assert [e.get("ISO") for e in ex] == [200] * 3 and ex[0]["XPTitle"] == "하나"


def test_write_options_live_in_settings(fresh, roll):
    b = fresh(_et())
    s = b.api_settings({})
    assert s["write_backup"] is False and s["write_memo_desc"] is True
    b.api_set_setting({"key": "write_backup", "value": True})
    assert b.api_settings({})["write_backup"] is True
    b.api_open({"path": str(roll)})
    b.api_write({"roll": ROLL})
    assert wait(b, "write").ok == 3 and len(list((roll / "_original").glob("*.jpg"))) == 3
