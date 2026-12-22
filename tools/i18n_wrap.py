"""한글 화면 문구를 tr()로 감싸는 일회성/보조 변환 도구.

사용:  python tools/i18n_wrap.py seoulstill [--dry]
- 문자열 상수(독스트링 제외)  "사진"            → tr("사진")
- f-string                    f"사진 {n}장"     → tr("사진 {0}장").format(n)
- 이미 tr(...) 안에 있는 문자열은 건드리지 않음. 필요한 파일에 `from ..i18n import tr` 추가.
새로 추가한 코드에도 다시 돌려도 안전하다 (이미 감싼 것은 그대로).
번역하면 안 되는 한글(템플릿 키 등)은 그 줄 끝에 '# i18n: skip' 을 단다.
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

HANGUL = re.compile(r"[가-힣]")
SKIP_FILES = {"i18n.py", "__init__.py", "__main__.py"}


def _has_hangul_fstr(n: ast.JoinedStr) -> bool:
    return any(isinstance(v, ast.Constant) and HANGUL.search(v.value) for v in n.values)


class Wrapper:
    def __init__(self, src: str):
        self.src = src
        self.b = src.encode("utf-8")
        self.line_start = [0]
        for line in self.b.splitlines(keepends=True):
            self.line_start.append(self.line_start[-1] + len(line))
        self.tree = ast.parse(src)
        self.skipped: list[str] = []
        self._collect()

    def off(self, line: int, col: int) -> int:
        return self.line_start[line - 1] + col

    def span(self, n) -> tuple[int, int]:
        return self.off(n.lineno, n.col_offset), self.off(n.end_lineno, n.end_col_offset)

    def _collect(self):
        skip: set[int] = set()
        for n in ast.walk(self.tree):
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body:
                first = n.body[0]
                if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                    skip.add(id(first.value))
            if isinstance(n, ast.JoinedStr):
                for v in n.values:
                    skip.add(id(v))
                    if isinstance(v, ast.FormattedValue) and v.format_spec is not None:
                        for w in ast.walk(v.format_spec):
                            skip.add(id(w))
            # 이미 tr("...") 로 감싼 것
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "tr":
                for a in n.args:
                    skip.add(id(a))
            # tr("...").format(...) 의 tr 인자도 위에서 처리됨
        self.targets = []
        lines = self.src.splitlines()
        for n in ast.walk(self.tree):
            if id(n) in skip:
                continue
            if hasattr(n, "lineno") and "i18n: skip" in lines[n.lineno - 1]:
                continue  # 번역하면 안 되는 문구 (템플릿 키 등): 줄 끝에 '# i18n: skip
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and HANGUL.search(n.value):
                self.targets.append(n)
            elif isinstance(n, ast.JoinedStr) and _has_hangul_fstr(n):
                self.targets.append(n)
        self.targets.sort(key=lambda n: self.span(n))

    def render(self, start: int, end: int, inside=None) -> str:
        """[start, end) 원문에 그 안의 대상(가장 바깥 것부터)을 바꿔 넣은 문자열."""
        out, pos = [], start
        for n in self.targets:
            s, e = self.span(n)
            if n is inside or s < pos or e > end:
                continue
            out.append(self.b[pos:s].decode("utf-8"))
            out.append(self.convert(n))
            pos = e
        out.append(self.b[pos:end].decode("utf-8"))
        return "".join(out)

    def convert(self, n) -> str:
        s, e = self.span(n)
        if isinstance(n, ast.Constant):
            return f"tr({self.b[s:e].decode('utf-8')})"
        tpl, args = [], []
        for v in n.values:
            if isinstance(v, ast.Constant):
                tpl.append(v.value.replace("{", "{{").replace("}", "}}"))
                continue
            field = str(len(args))
            if v.conversion != -1:
                field += "!" + chr(v.conversion)
            if v.format_spec is not None:
                parts = v.format_spec.values
                if any(not isinstance(p, ast.Constant) for p in parts):
                    self.skipped.append(self.b[s:e].decode("utf-8"))
                    return self.b[s:e].decode("utf-8")
                field += ":" + "".join(p.value for p in parts)
            tpl.append("{" + field + "}")
            vs, ve = self.span(v.value)
            args.append(self.render(vs, ve).strip())
        return f"tr({''.join(tpl)!r}).format({', '.join(args)})"

    def result(self) -> str:
        return self.render(0, len(self.b))


def add_import(src: str, rel: str) -> str:
    tree = ast.parse(src)
    if any(isinstance(n, ast.ImportFrom) and n.module and n.module.endswith("i18n")
           and any(a.name == "tr" for a in n.names) for n in tree.body):
        return src
    last = None
    for n in tree.body:
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            last = n
        elif last is not None or not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)):
            if last is not None:
                break
    lines = src.splitlines(keepends=True)
    at = last.end_lineno if last is not None else 0
    lines.insert(at, f"from {rel}i18n import tr\n")
    return "".join(lines)


def process(path: Path, pkg: Path, dry: bool) -> int:
    src = path.read_text(encoding="utf-8")
    w = Wrapper(src)
    if not w.targets:
        return 0
    new = w.result()
    depth = len(path.relative_to(pkg).parts) - 1
    new = add_import(new, "." * (depth + 1))
    compile(new, str(path), "exec")
    for s in w.skipped:
        print(f"  ! 건너뜀 (중첩 서식): {path}: {s[:80]}")
    if not dry:
        path.write_text(new, encoding="utf-8")
    return len(w.targets)


def main(argv: list[str]) -> None:
    pkg = Path(argv[0])
    dry = "--dry" in argv
    total = 0
    for f in sorted(pkg.rglob("*.py")):
        if f.name in SKIP_FILES:
            continue
        n = process(f, pkg, dry)
        if n:
            print(f"{n:4d}  {f}")
        total += n
    print(f"합계 {total}개 문구")


if __name__ == "__main__":
    main(sys.argv[1:] or ["seoulstill"])
