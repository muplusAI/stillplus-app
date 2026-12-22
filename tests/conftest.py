import importlib.util
import os

import pytest
from PIL import Image, ImageDraw

# 테스트는 한국어 원문 기준 (사용자 PC 언어 설정과 무관하게)
os.environ.setdefault("STILLPLUS_LANG", "ko")

# Pro 코드(seoulstill/pro)가 없으면 (공개 저장소) tests/pro 는 건너뛴다
PRO_AVAILABLE = importlib.util.find_spec("seoulstill.pro") is not None
collect_ignore = [] if PRO_AVAILABLE else ["pro"]


@pytest.fixture()
def roll(tmp_path):
    d = tmp_path / "roll"
    d.mkdir()
    for i, c in enumerate([(90, 120, 160), (160, 120, 90), (60, 160, 70)]):
        im = Image.new("RGB", (600, 400), c)
        ImageDraw.Draw(im).ellipse((150, 80, 450, 320), fill=(230, 220, 200))
        im.save(d / f"scan_{i + 1:03d}.jpg", quality=90)
    return d


@pytest.fixture()
def be(tmp_path, roll, monkeypatch):
    import seoulstill.edition
    monkeypatch.setattr(seoulstill.edition, "PRO_ENABLED", PRO_AVAILABLE)   # Pro 가 있으면 Pro API 도 함께 점검
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "cfg"))
    from seoulstill.core.presets import PresetStore
    from seoulstill.web.server import Backend
    b = Backend(presets=PresetStore(tmp_path / "presets.json"), exiftool=False)
    b.api_open({"path": str(roll)})
    b.api_roll({"roll": {"camera": "Nikon FM2", "lens": "Nikkor 50mm f/1.4 AI-S", "film": "Kodak Ektar 100",
                         "iso": "100", "date": "2026-04-05", "title": "봄 산책"}})
    return b
