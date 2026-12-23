"""0.4.0 이름 변경(SeoulStill → Still+) 호환: 예전 이름으로 남은 데이터도 그대로 쓰여야 한다."""
import json

from seoulstill import paths
from seoulstill.core import sidecar
from seoulstill.core.imaging import Adjust
from seoulstill.core.library import scan_folder

from test_core import make_scans


# ---------------------------------------------------------------- 사이드카
def test_legacy_sidecar_read_then_migrated_on_save(tmp_path):
    make_scans(tmp_path, 2)
    raw = {p.name: p.read_bytes() for p in tmp_path.glob("*.jpg")}
    old = tmp_path / sidecar.LEGACY_FILENAME   # legacy
    photos = scan_folder(tmp_path)
    old.write_text(json.dumps({"version": 1,
                               "adjust": {photos[0].name: Adjust(temperature=15).to_dict()},
                               "history": [{"kind": "rename", "title": "t"}],
                               "uploads": [{"at": "2026-01-01"}]}, ensure_ascii=False), encoding="utf-8")
    assert sidecar.path_of(tmp_path) == old
    # 읽기: 보정 · 작업 기록 · 업로드 기록 그대로
    assert sidecar.load_into(photos) == {} and photos[0].adjust.temperature == 15
    assert sidecar.read_doc(tmp_path)["history"][0]["kind"] == "rename"
    assert sidecar.uploads(tmp_path) == [{"at": "2026-01-01"}]
    # 저장: 새 이름으로, 예전 파일은 사라짐, 다른 항목도 그대로 따라옴
    sidecar.save(photos)
    new = tmp_path / sidecar.FILENAME
    assert new.exists() and not old.exists()
    doc = json.loads(new.read_text(encoding="utf-8"))
    assert doc["history"] and doc["uploads"] and photos[0].name in doc["adjust"]
    # 원본 사진은 바이트까지 그대로
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*.jpg")} == raw


def test_legacy_sidecar_migrated_by_set_key_and_add_upload(tmp_path):
    old = tmp_path / sidecar.LEGACY_FILENAME   # legacy
    old.write_text(json.dumps({"version": 1, "history": [{"kind": "a"}]}), encoding="utf-8")
    sidecar.add_upload(tmp_path, {"at": "x"})
    assert not old.exists()
    doc = sidecar.read_doc(tmp_path)
    assert doc["history"] == [{"kind": "a"}] and doc["uploads"] == [{"at": "x"}]
    old.write_text("{}", encoding="utf-8")       # 둘 다 있으면 새 이름이 우선, 쓰면 예전 것은 지움
    assert sidecar.path_of(tmp_path) == tmp_path / sidecar.FILENAME
    sidecar.set_key(tmp_path, "history", [])
    assert not old.exists() and sidecar.read_doc(tmp_path)["uploads"] == [{"at": "x"}]


def test_empty_doc_removes_legacy_too(tmp_path):
    make_scans(tmp_path, 1)
    old = tmp_path / sidecar.LEGACY_FILENAME   # legacy
    photos = scan_folder(tmp_path)
    old.write_text(json.dumps({"version": 1, "adjust": {photos[0].name: Adjust(temperature=5).to_dict()}}),
                   encoding="utf-8")
    sidecar.load_into(photos)
    photos[0].adjust = None
    sidecar.save(photos)
    assert not old.exists() and not (tmp_path / sidecar.FILENAME).exists()


# ---------------------------------------------------------------- 설정 폴더
def _base(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "_config_base", lambda: tmp_path)


def test_legacy_config_dir_copied(monkeypatch, tmp_path):
    _base(monkeypatch, tmp_path)
    old = tmp_path / paths.LEGACY_APP_DIR   # legacy
    (old / "boards").mkdir(parents=True)
    for name, body in {"settings.json": '{"language": "en"}', "presets.json": '{"films": []}',
                       "recent.json": '["C:/roll"]', "boards/a.json": "{}"}.items():
        (old / name).write_text(body, encoding="utf-8")
    d = paths.config_dir()
    assert d == tmp_path / "StillPlus"
    assert (d / "settings.json").read_text(encoding="utf-8") == '{"language": "en"}'
    assert (d / "presets.json").exists() and (d / "recent.json").exists() and (d / "boards" / "a.json").exists()
    assert (old / "settings.json").exists()                 # 예전 폴더는 그대로
    (d / "settings.json").write_text('{"language": "ko"}', encoding="utf-8")
    paths.config_dir()                                        # 두 번째부터는 다시 복사하지 않음
    assert (d / "settings.json").read_text(encoding="utf-8") == '{"language": "ko"}'


def test_fresh_config_dir(monkeypatch, tmp_path):
    _base(monkeypatch, tmp_path)
    assert paths.config_dir().is_dir() and not (tmp_path / paths.LEGACY_APP_DIR).exists()


# ---------------------------------------------------------------- 환경 변수
def test_env_new_first_then_legacy(monkeypatch):
    monkeypatch.delenv("STILLPLUS_LANG", raising=False)
    monkeypatch.setenv("SEOULSTILL_LANG", "en")   # legacy
    assert paths.env("LANG") == "en"
    monkeypatch.setenv("STILLPLUS_LANG", "ko")
    assert paths.env("LANG") == "ko"
    monkeypatch.delenv("STILLPLUS_X", raising=False)
    monkeypatch.delenv("SEOULSTILL_X", raising=False)   # legacy
    assert paths.env("X", "d") == "d"


def test_language_from_legacy_env(monkeypatch):
    from seoulstill import i18n
    monkeypatch.delenv("STILLPLUS_LANG", raising=False)
    monkeypatch.setenv("SEOULSTILL_LANG", "en")   # legacy
    assert i18n.resolve_language() == "en"
    monkeypatch.setenv("STILLPLUS_LANG", "ko")
    assert i18n.resolve_language() == "ko"


# ---------------------------------------------------------------- 키체인 · 라이선스
class FakeKeyring:
    def __init__(self):
        self.d = {}

    def get_password(self, s, u):
        return self.d.get((s, u))

    def set_password(self, s, u, v):
        self.d[(s, u)] = v

    def delete_password(self, s, u):
        self.d.pop((s, u), None)


def test_keyring_moves_legacy_entry():
    kr = FakeKeyring()
    kr.set_password("SeoulStill.Naver", "token", "abc")   # legacy
    assert paths.keyring_get(kr, "Naver", "token") == "abc"
    assert kr.d == {("StillPlus.Naver", "token"): "abc"}
    assert paths.keyring_get(kr, "gdrive", "token") is None
