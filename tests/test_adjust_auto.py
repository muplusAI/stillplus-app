"""자동 보정 켜짐/꺼짐(Adjust.auto) · 예전 구역 스위치 값(off) 옮기기 · 반전한 사진의 자동 수평."""
from PIL import Image, ImageDraw

from seoulstill.core.curves import default_curves
from seoulstill.core.imaging import Adjust, apply_adjust
from seoulstill.web.server import Backend


def _adj(**kw) -> Adjust:
    a = Adjust(temperature=30, saturation=-20, rotate=90, angle=1.5, flip=True)
    a.curves["rgb"] = [[0, 0], [128, 160], [255, 255]]
    for k, v in kw.items():
        setattr(a, k, v)
    return a


def test_old_off_sections_become_blank():
    d = _adj().to_dict()
    assert "off" not in d and "auto" not in d
    a = Adjust.from_dict({**d, "off": ["geo", "color", "bogus"]})
    assert (a.rotate, a.angle, a.flip, a.temperature, a.saturation) == (0, 0.0, False, 0, 0)
    assert a.curves["rgb"] == [[0, 0], [128, 160], [255, 255]] and a.has_effect()
    im = Image.new("RGB", (40, 20), (100, 120, 140))
    out = apply_adjust(im, Adjust.from_dict({**d, "off": ["geo", "tone", "color"]}))
    assert out.size == (40, 20) and out.getpixel((5, 5)) == (100, 120, 140)


def test_auto_roundtrip_and_reset():
    a = _adj(auto={"tilt": {"prev": 0.5}, "level": {"mode": "ch", "prev": default_curves(), "text": "x"}})
    b = Adjust.from_dict(a.to_dict())
    assert b.auto == a.auto
    b.reset("tone")
    assert "level" not in b.auto and "tilt" in b.auto and b.angle == 1.5
    for bad in ({"level": {"mode": "rgb"}}, {"level": 3}, [1], {"tilt": {"prev": "x"}}):
        assert Adjust.from_dict({"auto": bad}).auto == {}


def test_auto_many_keeps_previous_and_copy_drops_mark(roll, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "cfg"))
    b = Backend(exiftool=False)
    b.api_open({"path": str(roll)})
    hand = {**Adjust().to_dict(), "curves": {**default_curves(), "rgb": [[0, 0], [100, 140], [255, 255]]}}
    b.api_edit_set({"row": 0, "adjust": hand})
    for mode in ("rgb", "ch"):                       # 두 번 해도 '누르기 전'은 손으로 넣은 커브
        b.api_edit_auto_all({"rows": [0], "mode": mode})
        while not b.jobs["auto_all"].done:
            pass
        lv = b.photos[0].adjust.auto["level"]
        assert lv["mode"] == mode and lv["prev"]["rgb"] == hand["curves"]["rgb"]
    b.api_edit_apply({"rows": [1], "adjust": b.photos[0].adjust.to_dict(), "parts": ["tone"]})
    assert b.photos[1].adjust.curves == b.photos[0].adjust.curves and not b.photos[1].adjust.auto


def test_auto_tilt_on_flipped_photo(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "cfg"))
    im = Image.new("RGB", (900, 600), (120, 150, 180))
    ImageDraw.Draw(im).rectangle((-400, 340, 1400, 1200), fill=(60, 90, 50))
    d = tmp_path / "tilt"
    d.mkdir()
    im.rotate(4, resample=Image.BICUBIC, fillcolor=(120, 150, 180)).save(d / "a.jpg")
    b = Backend(exiftool=False)
    b.api_open({"path": str(d)})
    x = b.api_edit_auto_tilt({"row": 0, "rotate": 0})["angle"]
    assert abs(x) > 3 and b.api_edit_auto_tilt({"row": 0, "rotate": 0, "flip": True})["angle"] == -x
