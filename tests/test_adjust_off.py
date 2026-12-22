"""보정 구역 켜고 끄기 (v6 토글): 값은 남기고 적용만 뺀다."""
from PIL import Image

from seoulstill.core.imaging import Adjust, apply_adjust


def _adj(**kw) -> Adjust:
    a = Adjust(temperature=30, saturation=-20, rotate=90, angle=1.5, flip=True)
    a.curves["rgb"] = [[0, 0], [128, 160], [255, 255]]
    for k, v in kw.items():
        setattr(a, k, v)
    return a


def test_effective_and_roundtrip():
    a = _adj(off=["geo", "color"])
    e = a.effective()
    assert (e.rotate, e.angle, e.flip, e.temperature, e.saturation) == (0, 0.0, False, 0, 0)
    assert e.curves["rgb"] == [[0, 0], [128, 160], [255, 255]]          # 톤은 켜져 있음
    assert (a.rotate, a.temperature) == (90, 30)                       # 원래 값은 그대로
    assert a.has_effect()
    a.off = ["geo", "tone", "color"]
    assert not a.has_effect() and not a.is_identity()                  # 값은 있지만 모두 꺼 둠
    d = a.to_dict()
    assert d["off"] == ["geo", "tone", "color"]
    assert Adjust.from_dict({**d, "off": ["geo", "bogus"]}).off == ["geo"]
    assert "off" not in _adj().to_dict()                               # 안 끄면 예전 형식 그대로


def test_apply_skips_off_sections():
    im = Image.new("RGB", (40, 20), (100, 120, 140))
    w, h = apply_adjust(im, _adj()).size
    assert h > w                                                       # 90° 회전 적용 (수평 자르기로 조금 작아짐)
    out = apply_adjust(im, _adj(off=["geo", "tone", "color"]))
    assert out.size == (40, 20) and out.getpixel((5, 5)) == (100, 120, 140)
