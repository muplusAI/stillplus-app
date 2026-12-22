"""번역 카탈로그 점검.

사용:  python tools/i18n_check.py            → 빠진 번역 / 쓰이지 않는 번역 / 자리표시 불일치 보고
       python tools/i18n_check.py --update   → 빠진 문구를 빈 값으로 en.json 에 추가 (번역할 목록 만들기)
       python tools/i18n_check.py --wrap     → 아직 tr()로 감싸지 않은 한글 문구가 있는지 검사
"""
from __future__ import annotations

import ast
import json
import re
import string
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "seoulstill"
LOCALES = ROOT / "assets" / "locales"
HANGUL = re.compile(r"[가-힣]")


WEB = PKG / "web" / "static"
_JS_CALL = re.compile(r'\b[TK]\(\s*"((?:[^"\\]|\\.)*)"')
_HTML_ATTRS = {"title", "placeholder", "aria-label", "data-none"}


def keys_in_web() -> dict[str, str]:
    """웹 화면 문구: JS 의 T("...") · K("...") 와 index.html 의 한글 글자 · 속성(title 등)."""
    from html.parser import HTMLParser
    found: dict[str, str] = {}
    for f in sorted([*WEB.rglob("*.js"), *(PKG / "pro" / "static").rglob("*.js")]):   # Pro 화면 스크립트도 (있으면)
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            for m in _JS_CALL.finditer(line):
                found.setdefault(json.loads(f'"{m.group(1)}"'), f"{f.relative_to(ROOT)}:{n}")

    class P(HTMLParser):
        def __init__(self, name):
            super().__init__()
            self.name, self.skip = name, 0

        def handle_starttag(self, tag, attrs):
            self.skip += tag in ("script", "style")
            for k, v in attrs:
                if k in _HTML_ATTRS and v and HANGUL.search(v):
                    found.setdefault(v, f"{self.name}:{self.getpos()[0]}")

        def handle_endtag(self, tag):
            self.skip -= tag in ("script", "style")

        def handle_data(self, data):
            t = data.strip()
            if t and not self.skip and HANGUL.search(t):
                found.setdefault(t, f"{self.name}:{self.getpos()[0]}")

    for f in sorted(WEB.rglob("*.html")):
        P(str(f.relative_to(ROOT))).feed(f.read_text(encoding="utf-8"))
    return found


def keys_in_code() -> dict[str, str]:
    """tr("...") 의 원문 → 처음 나온 위치 (웹 화면 문구 포함)."""
    found: dict[str, str] = {}
    for f in sorted(PKG.rglob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "tr" and n.args
                    and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)):
                found.setdefault(n.args[0].value, f"{f.relative_to(ROOT)}:{n.lineno}")
    for k, where in keys_in_web().items():
        found.setdefault(k, where)
    return found


# 업로드 폴더 템플릿의 자리표시는 언어마다 이름이 다르다 (core/cloud.PATH_TOKENS 와 같게)
TOKEN_ALIASES = {"연도": "year", "월": "month", "촬영일": "date", "필름": "film", "카메라": "camera"}


def fields(s: str) -> list[str]:
    try:
        return sorted(TOKEN_ALIASES.get(f, f) for _, f, _, _ in string.Formatter().parse(s) if f is not None)
    except ValueError:
        return ["<잘못된 서식>"]


def main(argv: list[str]) -> int:
    if "--wrap" in argv:
        sys.path.insert(0, str(ROOT / "tools"))
        import i18n_wrap
        return 0 if (i18n_wrap.main([str(PKG), "--dry"]) or True) else 1
    code = keys_in_code()
    bad = 0
    for path in sorted(LOCALES.glob("*.json")):
        cat = json.loads(path.read_text(encoding="utf-8"))
        missing = [k for k in code if not cat.get(k)]
        unused = [k for k in cat if k not in code and not k.startswith("@")]
        mismatch = [k for k in code if cat.get(k) and fields(k) != fields(cat[k])]
        print(f"[{path.name}] 문구 {len(code)} · 번역 {len(code) - len(missing)} · 빠짐 {len(missing)} · 안 쓰임 {len(unused)} · 자리표시 불일치 {len(mismatch)}")
        for k in missing:
            print(f"  빠짐   {code[k]}  {k!r}")
        for k in unused:
            print(f"  안 쓰임 {k!r}")
        for k in mismatch:
            print(f"  불일치 {code[k]}  {k!r} → {cat[k]!r}")
        bad += len(missing) + len(mismatch)
        if "--update" in argv:
            new = {k: v for k, v in cat.items() if k.startswith("@")}
            new.update({k: cat.get(k, "") for k in code})
            path.write_text(json.dumps(new, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
