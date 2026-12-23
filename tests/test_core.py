from datetime import date, datetime
from pathlib import Path

from PIL import Image

from seoulstill.core import organize, rename
from seoulstill.core.imaging import Adjust, ExportSettings, export_one, target_size
from seoulstill.core.library import scan_folder
from seoulstill.core.models import CameraPreset, FilmPreset, FrameInfo, LensPreset, RollInfo, roll_to_tags


def make_scans(tmp: Path, n=3):
    for i in range(1, n + 1):
        Image.new("RGB", (600, 400), (120, 100, 80)).save(tmp / f"SCAN_{i}.tif")
    Image.new("RGB", (10, 10)).save(tmp / "SCAN_10.jpg")
    (tmp / "notes.txt").write_text("x")


ROLL = RollInfo(camera=CameraPreset("Nikon FM2", "Nikon", "FM2"),
                lens=LensPreset("50mm f/1.4", focal_length=50, max_aperture=1.4),
                film=FilmPreset("Kodak Ektar 100", 100), start=date(2026, 4, 5))


def test_scan_natural_sort(tmp_path):
    make_scans(tmp_path)
    names = [p.name for p in scan_folder(tmp_path)]
    assert names == ["SCAN_1.tif", "SCAN_2.tif", "SCAN_3.tif", "SCAN_10.jpg"]


def test_roll_to_tags():
    t = roll_to_tags(ROLL, FrameInfo(f_number=8, exposure_time="1/250"))
    assert t["Make"] == "Nikon" and t["Model"] == "Nikon FM2"
    assert t["ISO"] == 100 and t["FNumber"] == 8 and t["ExposureTime"] == "1/250"
    assert t["DateTimeOriginal"] == "2026:04:05 12:00:00"


def test_rename_plan_and_apply_undo(tmp_path):
    make_scans(tmp_path)
    photos = scan_folder(tmp_path)
    for p in photos:
        p.exif["DateTimeOriginal"] = "2026:04:05 12:00:00"
    plans, conflicts = rename.plan_renames(photos, ["date", "frame", "film"], "_", ROLL)
    assert not conflicts
    assert plans[0].dst.name == "20260405_01_Ektar100.tif"
    journal = rename.apply_renames(plans)
    assert (tmp_path / "20260405_04_Ektar100.jpg").exists()
    rename.undo_renames(journal)
    assert (tmp_path / "SCAN_10.jpg").exists()


def test_rename_conflict(tmp_path):
    make_scans(tmp_path)
    photos = scan_folder(tmp_path)
    _, conflicts = rename.plan_renames(photos, ["film"], "_", ROLL)  # 모두 Ektar100.tif → 충돌
    assert conflicts


def test_organize_by_shot_date(tmp_path):
    make_scans(tmp_path)
    photos = scan_folder(tmp_path)
    photos[0].exif["DateTimeOriginal"] = "2026:04:05 12:00:00"
    photos[1].exif["DateTimeOriginal"] = "2026:03:30 12:00:00"
    plans, missing = organize.plan_moves(photos, tmp_path / "out", "ym")
    assert len(plans) == 2 and len(missing) == 2
    assert organize.summarize(plans, tmp_path / "out") == {"2026/03": 1, "2026/04": 1}
    organize.apply_moves(plans)
    assert (tmp_path / "out" / "2026" / "04" / "SCAN_1.tif").exists()


def test_export_resize(tmp_path):
    make_scans(tmp_path, 1)
    s = ExportSettings(long_edge=300, adjust=Adjust(rotate=90))
    dst = export_one(tmp_path / "SCAN_1.tif", tmp_path / "web", s)
    assert dst.name == "SCAN_1_web.jpg"
    assert Image.open(dst).size == (200, 300)
    assert target_size(600, 400, ExportSettings(long_edge=1600)) == (600, 400)  # 확대 안 함


# ---------------------------------------------------------------- 커브 · 자동 레벨 · 사이드카
from seoulstill.core import sidecar
from seoulstill.core.curves import apply_dropper, auto_levels, channel_luts, curve_lut, default_curves
from seoulstill.core.imaging import apply_adjust


def test_curve_lut_linear_and_monotone():
    assert curve_lut([[0, 0], [255, 255]]) == list(range(256))
    s = curve_lut([[0, 0], [64, 40], [192, 216], [255, 255]])
    assert s[64] == 40 and s[192] == 216
    assert all(b >= a for a, b in zip(s, s[1:]))  # 단조 증가 (출렁임 없음)
    assert curve_lut([[20, 0], [230, 255]])[10] == 0  # 검정점 아래는 0


def test_channel_then_master_order():
    c = default_curves()
    c["r"] = [[0, 0], [128, 200], [255, 255]]
    c["rgb"] = [[0, 0], [255, 128]]
    r, g, b = channel_luts(c)
    assert r[128] == curve_lut(c["rgb"])[200] and g[255] == 128


def test_auto_levels_stretches_range():
    im = Image.new("RGB", (100, 100), (60, 60, 60))
    im.paste((180, 170, 150), (0, 0, 50, 100))
    curves, text = auto_levels(im, "rgb")
    lo, hi = curves["rgb"][0][0], curves["rgb"][-1][0]
    assert 55 <= lo <= 61 and 160 <= hi <= 175
    out = apply_adjust(im, Adjust(curves=curves))
    assert out.getpixel((99, 0))[0] < 5  # 가장 어두운 곳 → 검정
    curves, _ = auto_levels(im, "ch")
    assert curves["b"][-1][0] < curves["r"][-1][0]  # 채널별로 다른 흰점


def test_droppers():
    c = apply_dropper(default_curves(), "white", (200, 190, 180))
    assert c["r"][-1] == [200, 255] and c["b"][-1] == [180, 255]
    c = apply_dropper(c, "gray", (120, 110, 90))
    assert [120, 107] in c["r"] and [90, 107] in c["b"]


def test_sidecar_roundtrip(tmp_path):
    make_scans(tmp_path, 2)
    photos = scan_folder(tmp_path)
    a = Adjust(temperature=20)
    a.curves["rgb"] = [[0, 0], [128, 150], [255, 255]]
    photos[0].adjust = a
    sidecar.save(photos)
    again = scan_folder(tmp_path)
    assert sidecar.load_into(again) == {}          # 사진별 값은 저장하지 않았음
    assert again[0].adjust.curves["rgb"][1] == [128, 150] and again[1].adjust is None
    again[0].adjust = None
    sidecar.save(again)
    assert not (tmp_path / sidecar.FILENAME).exists()


def test_backup_to_original_folder(tmp_path):
    from seoulstill.core.exiftool import backup_original
    make_scans(tmp_path, 1)
    src = tmp_path / "SCAN_1.tif"
    legacy = tmp_path / "SCAN_10.jpg_original"
    legacy.write_bytes(b"old")
    b = backup_original(src)
    assert b == tmp_path / "_original" / "SCAN_1.tif" and b.read_bytes() == src.read_bytes()
    src.write_bytes(b"changed")
    assert backup_original(src) is None                       # 첫 원본은 덮어쓰지 않음
    assert (tmp_path / "_original" / "SCAN_1.tif").read_bytes() != b"changed"
    backup_original(tmp_path / "SCAN_10.jpg")                  # 예전 *_original 정리
    assert not legacy.exists() and (tmp_path / "_original" / "SCAN_10.jpg").read_bytes() == b"old"
    assert [p.name for p in scan_folder(tmp_path)] == ["SCAN_1.tif", "SCAN_10.jpg"]  # 백업 폴더는 목록에 안 뜸


# ---------------------------------------------------------------- 프리셋
from seoulstill.core.models import KitPreset, push_pull_text
from seoulstill.core.presets import PresetStore


def test_push_pull_and_35mm_equiv():
    assert push_pull_text(400, 1600) == "push +2" and push_pull_text(400, 200) == "pull -1"
    assert push_pull_text(400, None) == ""
    rb = CameraPreset("RB67", "Mamiya", "RB67", mount="Mamiya RB", format="67")
    lens = LensPreset("127mm", focal_length=127, max_aperture=3.8)
    hp5 = FilmPreset("Ilford HP5 Plus", 400, make="Ilford", kind="bw")
    t = roll_to_tags(RollInfo(camera=rb, lens=lens, film=hp5, exposure_iso=1600))
    assert t["ISO"] == 1600 and t["FocalLengthIn35mmFormat"] == 265
    assert t["UserComment"] == "Ilford HP5 Plus @1600 (push +2)" and t["XPKeywords"] == "Ilford HP5 Plus"
    assert "ImageDescription" not in t  # 필름 이름은 제목에 넣지 않음
    assert t["LensInfo"] == "127 127 3.8 3.8"


def test_preset_store_roundtrip_and_mounts(tmp_path):
    store = PresetStore(tmp_path / "p.json")
    fm2 = store.camera("Nikon FM2")
    assert all(l.mount in ("", "Nikon F") for l in store.lenses_for(fm2))
    assert store.camera("Contax T2").fixed_lens and store.lens(store.camera("Contax T2").fixed_lens)
    store.kits.append(KitPreset("산책", "Nikon FM2", "Nikkor 50mm f/1.4 AI-S", "Kodak Portra 400", "뮤플러스"))
    store.save()
    again = PresetStore(tmp_path / "p.json")
    assert again.kits[0].artist == "뮤플러스"
    # 모르는 항목이 섞인 파일도 읽고, 같은 이름은 건너뛰며 합친다
    (tmp_path / "x.json").write_text('{"films":[{"name":"Cinestill 800T","iso":800,"kind":"cine","foo":1},{"name":"Kodak Ektar 100","iso":100}]}', encoding="utf-8")
    assert again.import_from(tmp_path / "x.json")["films"] == 1
    assert again.unique_name("films", "Cinestill 800T") == "Cinestill 800T (2)"


def test_film_token_strips_make(tmp_path):
    make_scans(tmp_path, 1)
    p = scan_folder(tmp_path)[0]
    roll = RollInfo(film=FilmPreset("Fujifilm Velvia 50", 50, make="Fujifilm"))
    assert rename.token_value("film", p, 0, roll) == "Velvia50"


def test_frame_and_title_tokens(tmp_path):
    make_scans(tmp_path, 1)
    p = scan_folder(tmp_path)[0]
    assert "seq" not in rename.TOKENS and "title" in rename.TOKENS        # 순번은 프레임과 같아 합침
    assert rename.token_value("frame", p, 4, ROLL, total=36) == "05"
    assert rename.token_value("frame", p, 4, ROLL, total=120) == "005"     # 100장 넘으면 세 자리
    assert rename.token_value("seq", p, 4, ROLL, total=36) == "05"         # 예전 이름도 그대로 동작
    roll = RollInfo(title="봄 산책")
    assert rename.token_value("title", p, 0, roll) == "봄_산책"             # EXIF 제목 없으면 롤 제목, 공백은 _
    p.exif["XPTitle"] = "예전 제목"
    assert rename.token_value("title", p, 0, roll) == "봄_산책"             # 롤 제목을 넣었으면 파일의 예전 제목보다 먼저
    p.own_title = " 서울숲:  벚꽃/길? "
    assert rename.token_value("title", p, 0, roll) == "서울숲_벚꽃길"        # 못 쓰는 문자 제거, 공백 여러 개도 _ 하나
    p.own_title, p.exif["XPTitle"] = "", "가" * 60
    assert rename.token_value("title", p, 0, RollInfo()) == "가" * rename.TITLE_MAX
    p.exif.pop("XPTitle")
    assert rename.token_value("title", p, 0, RollInfo()) == ""             # 제목이 없으면 빠짐


# ---------------------------------------------------------------- 수평 · 회전
from PIL import ImageDraw
from seoulstill.core.imaging import apply_geometry, crop_ratio, detect_tilt


def _scene():
    im = Image.new("RGB", (900, 600), (140, 160, 175))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 340, 900, 600], fill=(80, 90, 70))
    d.rectangle([180, 150, 205, 340], fill=(40, 35, 30))
    return im


def test_detect_tilt_finds_correction():
    for tilt in (-3.0, 2.4, 5.0):
        tilted = _scene().rotate(-tilt, resample=Image.BICUBIC, fillcolor=(0, 0, 0))
        assert abs(detect_tilt(tilted) + tilt) <= 0.2


def test_straighten_autocrop_flip_and_roundtrip(tmp_path):
    im = _scene()
    a = Adjust(angle=3.0)
    out = apply_geometry(im, a)
    assert out.size[0] < 900 and abs(out.size[0] / out.size[1] - 1.5) < 0.01   # 같은 비율로 잘림
    assert out.getpixel((0, 0)) != (0, 0, 0)                                    # 빈 모서리 없음
    assert apply_geometry(im, Adjust(angle=3.0, auto_crop=False)).getpixel((0, 0)) == (0, 0, 0)
    assert apply_geometry(im, Adjust(rotate=90, flip=True)).size == (600, 900)
    assert 0.1 < crop_ratio(900, 600, 3) < 0.2
    d = Adjust(angle=-1.5, flip=True, auto_crop=False).to_dict()
    b = Adjust.from_dict(d)
    assert (b.angle, b.flip, b.auto_crop) == (-1.5, True, False) and not b.is_identity()


def test_organize_roll_folder_date_film(tmp_path):
    make_scans(tmp_path)
    photos = scan_folder(tmp_path)
    photos[0].exif["DateTimeOriginal"] = "2026:04:07 12:00:00"
    photos[1].exif["DateTimeOriginal"] = "2026:04:05 12:00:00"
    roll = RollInfo(film=FilmPreset("Kodak Ektar 100", 100))
    plans, _ = organize.plan_moves(photos, tmp_path / "out", "yroll", "shot", roll)
    # 롤 번호 없이 첫 촬영일 + 필름, 같은 롤은 한 폴더
    assert organize.summarize(plans, tmp_path / "out") == {"2026/2026-04-05_Ektar100": 2}


def test_frame_memo_time_gps():
    t = roll_to_tags(ROLL, FrameInfo(shot_date=date(2026, 4, 5), time="10:12", memo="빨간 문", place="성수동",
                                     lat=37.5, lon=127.05))
    assert t["DateTimeOriginal"] == "2026:04:05 10:12:00"
    assert t["UserComment"].endswith("· 빨간 문")
    assert t["ImageDescription"] == "" and t["XPTitle"] == ""   # 제목이 없으면 비워서 예전 값을 지움
    assert t["GPSLatitudeRef"] == "N" and t["GPSLongitude"] == 127.05 and t["XMP-photoshop:City"] == "성수동"


def test_title_subject_rating():
    roll = RollInfo(film=FilmPreset("Kodak Portra 160", 160), title="봄 산책", subject="성수동", rating=3)
    t = roll_to_tags(roll, FrameInfo(title="빨간 문", rating=5))
    assert t["XPTitle"] == t["ImageDescription"] == t["XMP-dc:Title"] == "빨간 문"   # 사진별 제목이 우선
    assert t["XPSubject"] == t["XMP-dc:Description"] == "성수동"
    assert t["Rating"] == 5 and t["RatingPercent"] == 99
    t2 = roll_to_tags(roll, FrameInfo())
    assert t2["XPTitle"] == "봄 산책" and t2["Rating"] == 3 and t2["RatingPercent"] == 50
    assert "Kodak" not in t2["XPTitle"] and "Kodak" not in t2["XPSubject"]


def test_retry_busy_file(monkeypatch):
    """Windows '다른 프로세스가 사용 중'(WinError 32)은 잠깐 기다렸다 다시 — 다른 오류는 바로."""
    from seoulstill.core import fsops
    monkeypatch.setattr(fsops.time, "sleep", lambda s: None)
    calls = []

    def busy_twice():
        calls.append(1)
        if len(calls) < 3:
            e = PermissionError(13, "busy")
            e.winerror = 32
            raise e
        return "ok"
    assert fsops.retry(busy_twice) == "ok" and len(calls) == 3

    def not_found():
        raise FileNotFoundError("x")
    import pytest
    with pytest.raises(FileNotFoundError):
        fsops.retry(not_found)
