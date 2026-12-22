import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


def test_catalog_complete():
    import i18n_check
    assert i18n_check.main([]) == 0  # 빠진 번역 · 자리표시 불일치 없음


def test_no_unwrapped_korean():
    import i18n_wrap
    pkg = ROOT / "seoulstill"
    left = {str(f): i18n_wrap.Wrapper(f.read_text(encoding="utf-8")).targets
            for f in pkg.rglob("*.py") if f.name not in i18n_wrap.SKIP_FILES}
    assert not {k: v for k, v in left.items() if v}, "tr()로 감싸지 않은 한글 문구가 있음: tools/i18n_wrap.py 실행"


def test_switch_language():
    from seoulstill import i18n
    try:
        i18n.set_language("en")
        assert i18n.tr("보정") == "Adjust"
        assert i18n.tr("{0}장 쓰기 완료").format(3) == "Wrote 3 photos"
        assert i18n.tr("번역 없는 문구") == "번역 없는 문구"
        i18n.set_language("ko")
        assert i18n.tr("보정") == "보정"
    finally:
        i18n.set_language("ko")
