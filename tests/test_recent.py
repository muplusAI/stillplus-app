"""최근 폴더 목록 (홈 화면)."""
from datetime import datetime
from pathlib import Path

from PIL import Image

from seoulstill.core import recent
from seoulstill.core.models import Photo


def _photos(folder: Path, n: int) -> list[Photo]:
    out = []
    for i in range(n):
        f = folder / f"scan_{i:03d}.jpg"
        Image.new("RGB", (60, 40), (200, 150, 100)).save(f)
        out.append(Photo(path=f, size_bytes=f.stat().st_size, mtime=datetime.now()))
    return out


def test_record_order_thumbs_and_remove(tmp_path, monkeypatch):
    monkeypatch.setattr(recent, "config_dir", lambda: tmp_path / "cfg")
    a, b = tmp_path / "2026-04 봄", tmp_path / "2026-03 흑백"
    a.mkdir(); b.mkdir()
    pa, pb = _photos(a, 4), _photos(b, 2)
    pa[0].exif = {"Model": "Nikon FM2", "LensModel": "Nikkor 50mm f/1.4", "XPKeywords": "Kodak Ektar 100"}
    recent.record(a, pa, "1 MB")
    recent.record(b, pb)
    items = recent.listing()
    assert [d["name"] for d in items] == ["2026-03 흑백", "2026-04 봄"]
    e = items[1]
    assert e["count"] == 4 and e["camera"] == "Nikon FM2" and e["film"] == "Kodak Ektar 100"
    assert len(e["thumbs"]) == 3 and e["thumbs"][0].startswith("data:image/jpeg;base64,")
    recent.record(a, pa)                       # 다시 열면 맨 앞으로, 요약은 유지
    assert recent.listing()[0]["name"] == "2026-04 봄"
    recent.update(a, film="Portra 400")
    assert recent.listing()[0]["film"] == "Portra 400"
    recent.remove(b)
    assert [d["name"] for d in recent.listing()] == ["2026-04 봄"]


def test_missing_and_max(tmp_path, monkeypatch):
    monkeypatch.setattr(recent, "config_dir", lambda: tmp_path / "cfg")
    for i in range(recent.MAX + 3):
        d = tmp_path / f"f{i}"; d.mkdir()
        recent.record(d, [], thumbs=False)
    assert len(recent.load()) == recent.MAX
    (tmp_path / f"f{recent.MAX + 2}").rmdir()
    assert recent.listing()[0]["missing"] is True
