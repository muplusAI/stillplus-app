"""웹 화면 백엔드(API) 점검 — 브라우저 없이 Backend 를 바로 부른다 (Qt 없이 돌아감)."""
import json
import threading
import urllib.request

import pytest
from PIL import Image, ImageDraw

from seoulstill.core.presets import PresetStore
from seoulstill.web.server import Backend, make_server




def test_open_and_set(be):
    st = be.api_state(None)
    assert [p["name"] for p in st["photos"]] == ["scan_001.jpg", "scan_002.jpg", "scan_003.jpg"]
    r = be.api_set({"rows": [0, 1], "key": "f", "val": "f/8"})
    assert [x["frame"]["f"] for x in r["rows"]] == ["8", "8"]
    assert "error" in be.api_set({"rows": [0], "key": "when", "val": "어제"})
    be.api_exclude({"rows": [2]})
    tags = dict(be.api_preview({"row": 0, "memo_desc": True})["tags"])
    assert tags["Model"] == "Nikon FM2" and tags["XPTitle"] == "봄 산책" and tags["FNumber"] == "8.0"
    assert len(be.targets()) == 2


def test_rename_and_undo(be, roll):
    plan = be.api_rename_plan({"tokens": ["date", "frame", "title"], "sep": "-"})
    assert plan["example"] == "20260405-01-봄_산책.jpg" and plan["conflicts"] == 0
    r = be.api_rename_do({"tokens": ["date", "frame", "title"], "sep": "-"})
    assert sorted(p.name for p in roll.glob("*.jpg"))[0] == "20260405-01-봄_산책.jpg"
    assert r["state"]["photos"][0]["name"] == "20260405-01-봄_산책.jpg"
    h = be.api_history(None)
    assert h["next"]
    top = h["items"][0]
    assert top["title"] == "이름 바꾸기" and top["count"] >= 1 and "→" in top["detail"] and top["kind"] == "rename"
    be.api_undo(None)
    assert sorted(p.name for p in roll.glob("*.jpg")) == ["scan_001.jpg", "scan_002.jpg", "scan_003.jpg"]


def test_organize_plan(be, tmp_path):
    j = be.api_org_plan({"dest": str(tmp_path / "out"), "struct": "ym", "basis": "file"})
    assert j["count"] == 3 and "└" in j["tree"]


def test_edit_and_export(be, roll, tmp_path):
    adj = {"curves": {"rgb": [[0, 0], [128, 160], [255, 255]], "r": [[0, 0], [255, 255]], "g": [[0, 0], [255, 255]],
                      "b": [[0, 0], [255, 255]]}, "temperature": 20, "saturation": 0, "rotate": 90, "angle": 0,
           "flip": False, "auto_crop": True}
    r = be.api_edit_set({"row": 0, "adjust": adj})
    assert r["count"] == 1 and r["rows"][0]["edited"]
    be.api_edit_flush(None)
    side = json.loads((roll / ".stillplus.json").read_text(encoding="utf-8"))
    assert side["adjust"]["scan_001.jpg"]["rotate"] == 90
    assert be.api_edit_auto_level({"row": 1, "mode": "rgb"})["curves"]["rgb"] != [[0, 0], [255, 255]]
    assert be.api_edit_photo({"row": 0})["adjust"]["temperature"] == 20
    out = tmp_path / "web"
    be.api_export_run({"edge": 300, "fmt": "JPEG", "quality": 80, "no_up": True, "meta": False, "adjust": True,
                       "suffix": "_w", "out": str(out)})
    job = be.jobs["export"]
    for _ in range(200):
        if job.done:
            break
        threading.Event().wait(0.05)
    assert job.result["done"] == 3
    assert Image.open(out / "scan_001_w.jpg").size == (200, 300)      # 90° 돌린 사진은 세로
    assert Image.open(out / "scan_002_w.jpg").size == (300, 200)


def test_presets(be):
    store = be.api_presets_get(None)["store"]
    store["cameras"].append({"name": "Pentax MX", "make": "Pentax", "format": "135"})
    tags = dict(be.api_presets_tags({"kind": "cameras", "item": store["cameras"][-1], "store": store})["tags"])
    assert tags == {"Make": "Pentax", "Model": "Pentax MX"}
    be.api_presets_save({"store": store})
    assert any(c["name"] == "Pentax MX" for c in be.api_init(None)["cameras"])


def test_http_token(be):
    srv, url, tok = make_server(be)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        base = url.split("?")[0]
        assert b"Still+" in urllib.request.urlopen(url).read()
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(base)                                   # 토큰 없으면 거절
        req = urllib.request.Request(base + "api/state", data=b"{}", headers={"X-Token": tok})
        assert len(json.loads(urllib.request.urlopen(req).read())["photos"]) == 3
        req = urllib.request.Request(base + "api/state", data=b"{}", headers={"X-Token": "x"})
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(req)
        assert urllib.request.urlopen(base + f"thumb/0?t={tok}&w=120").read()[:2] == b"\xff\xd8"
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(base + "static/../server.py")
    finally:
        srv.shutdown()


# ---------------------------------------------------------------- 2단계: 한 번에 이름 바꾸고 정리
TPL = {"tokens": ["date", "frame", "title"], "sep": "-"}


def _org(dest, copy=False, on=True):
    return {**TPL, "org": {"on": on, "dest": str(dest), "struct": "ym", "basis": "shot", "copy": copy}}


def test_files_plan_parts_and_excluded(be, tmp_path):
    be.api_exclude({"rows": [1]})
    j = be.api_files_plan(_org(tmp_path / "out"))
    assert [r["state"] for r in j["rows"]] == ["change", "ex", "change"]
    assert j["changed"] == 2 and j["excluded"] == 1 and j["conflicts"] == 0
    r0 = j["rows"][0]
    assert r0["rel"] == "2026/04/" and r0["dst"] == "20260405-01-봄_산책.jpg"
    assert [t for _x, t in r0["parts"]] == ["date", "", "frame", "", "title", ""]
    assert "2026 / 04" in j["tree"] and j["new_dirs"] == ["2026/04"]
    assert j["rows"][2]["dst"] == "20260405-03-봄_산책.jpg"      # 2번을 빼도 3번은 03 — 필름 컷 번호 그대로
    assert be.api_rename_plan(TPL)["rows"][1]["dst"] == "20260405-03-봄_산책.jpg"


def test_files_do_rename_only_one_history_line(be, roll):
    r = be.api_files_do(_org("", on=False))
    assert "error" not in r
    assert sorted(p.name for p in roll.glob("*.jpg"))[0] == "20260405-01-봄_산책.jpg"
    h = be.api_history(None)
    assert len(h["items"]) == 1 and h["items"][0]["kind"] == "rename"
    be.api_undo(None)
    assert sorted(p.name for p in roll.glob("*.jpg")) == ["scan_001.jpg", "scan_002.jpg", "scan_003.jpg"]


def test_files_do_move_rename_and_undo_in_one(be, roll, tmp_path):
    out = tmp_path / "out"
    r = be.api_files_do(_org(out))
    assert "error" not in r, r
    assert not list(roll.glob("*.jpg"))
    assert sorted(p.name for p in (out / "2026" / "04").glob("*.jpg"))[0] == "20260405-01-봄_산책.jpg"
    assert r["state"]["photos"][0]["name"] == "20260405-01-봄_산책.jpg"
    h = be.api_history(None)
    assert len(h["items"]) == 1
    top = h["items"][0]
    assert top["kind"] == "move" and top["title"] == "이름 바꾸기 · 폴더 이동" and top["count"] == 3
    be.api_undo(None)                                  # 한 번에 이름 · 위치 모두 원래대로
    assert sorted(p.name for p in roll.glob("*.jpg")) == ["scan_001.jpg", "scan_002.jpg", "scan_003.jpg"]
    assert be.api_files_init(None)["dests"][0] == str(out)


def test_files_do_copy_leaves_originals(be, roll, tmp_path):
    out = tmp_path / "out"
    before = {p.name: p.read_bytes() for p in roll.glob("*.jpg")}
    r = be.api_files_do(_org(out, copy=True))
    assert "error" not in r, r
    assert {p.name: p.read_bytes() for p in roll.glob("*.jpg")} == before          # 원본은 이름도 내용도 그대로
    copies = sorted((out / "2026" / "04").glob("*.jpg"))
    assert [p.name for p in copies][0] == "20260405-01-봄_산책.jpg" and len(copies) == 3
    assert r["state"]["photos"][0]["name"] == "scan_001.jpg"
    h = be.api_history(None)
    assert len(h["items"]) == 1 and h["items"][0]["kind"] == "copy" and h["items"][0]["title"] == "새 이름으로 복사"
    be.api_undo(None)
    assert not list((out / "2026" / "04").glob("*.jpg")) and {p.name for p in roll.glob("*.jpg")} == set(before)


def test_files_conflict_blocks(be, tmp_path):
    out = tmp_path / "out"
    (out / "2026" / "04").mkdir(parents=True)
    (out / "2026" / "04" / "20260405-02-봄_산책.jpg").write_bytes(b"x")
    j = be.api_files_plan(_org(out))
    assert j["conflicts"] == 1 and j["rows"][1]["state"] == "bad"
    assert "error" in be.api_files_do(_org(out))


def test_help_info(be):
    j = be.api_help_info(None)
    assert j["config"] and j["contact"] == "jhkim@muplus.co.kr"
    assert j["releases"].startswith("https://github.com/muplusAI/stillplus-releases")
    assert j["mail_subject"].startswith("[Still+ ")
