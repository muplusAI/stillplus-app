"""빌드한 앱에 실제로 들어간 구성 요소의 라이선스 원문을 THIRD_PARTY_LICENSES 폴더로 모은다.

사용:  python tools/collect_licenses.py dist/StillPlus
       → dist/StillPlus/THIRD_PARTY_LICENSES/  (README.txt 목록 + 구성 요소별 폴더)
       Mac: python tools/collect_licenses.py dist/StillPlus.app build/StillPlus
       → dist/StillPlus.app/Contents/Resources/THIRD_PARTY_LICENSES/

- 파이썬 패키지: 빌드 결과(_internal)에 들어간 모듈만 골라, 패키지가 가진 LICENSE/NOTICE 파일을 복사
- Qt/PySide6: 패키지에 원문이 없으므로 licenses/ 의 LGPL·GPL 전문 + 고지문(Qt-NOTICE.txt)
- ExifTool: licenses/ 의 고지문 + Artistic License, 그리고 exiftool_files 안의 라이선스 파일
- Python: 설치 폴더의 LICENSE.txt (Windows 판에는 OpenSSL·zlib 등 동봉 라이브러리 고지 포함)
"""
from __future__ import annotations

import importlib.metadata as md
import re
import shutil
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "licenses"
LIC_RE = re.compile(r"(LICEN[CS]E|COPYING|NOTICE|AUTHORS|COPYRIGHT)", re.I)
SKIP = {"pip", "setuptools", "wheel", "altgraph", "pyinstaller-hooks-contrib", "packaging", "pefile",
        "macholib"}


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)


def _top_levels(dist) -> set[str]:
    names = set()
    tl = dist.read_text("top_level.txt")
    if tl:
        names |= {x.strip() for x in tl.splitlines() if x.strip()}
    for f in dist.files or []:
        first = str(f).split("/")[0]
        if not first.endswith((".dist-info", ".egg-info", ".data")) and first != "..":
            names.add(first.split(".")[0])
    return names


def _pyz_modules(build_dir: Path) -> set[str]:
    """PyInstaller 빌드 기록(PYZ-00.toc)에서 exe 안에 묶인 파이썬 모듈의 최상위 이름."""
    mods = set()
    for toc in build_dir.glob("PYZ-*.toc"):
        mods |= {m.split(".")[0] for m in re.findall(r"\('([A-Za-z_][\w.]*)'", toc.read_text(errors="ignore"))}
    return mods


def _bundled(internal: Path, names: set[str], pyz: set[str]) -> bool:
    if names & pyz:
        return True
    for n in names:
        if (internal / n).exists() or list(internal.glob(f"{n}*.pyd")) or list(internal.glob(f"{n}*.so")):
            return True
    return False


def _license_name(dist) -> str:
    m = dist.metadata
    expr = m.get("License-Expression")
    if expr:
        return expr
    lic = (m.get("License") or "").strip()
    if lic and len(lic) < 60 and "\n" not in lic:
        return lic
    for c in m.get_all("Classifier") or []:
        if c.startswith("License ::"):
            return c.split("::")[-1].strip()
    return "라이선스 파일 참고"


def main(app_dir: str, build_dir: str | None = None) -> None:
    app = Path(app_dir)
    pyz = _pyz_modules(Path(build_dir) if build_dir else ROOT / "build" / app.name)
    mac = app.suffix == ".app"
    if mac:   # PyInstaller Mac 앱: 실행 부품은 Contents/Frameworks, 데이터는 Contents/Resources
        pyz = _pyz_modules(Path(build_dir) if build_dir else ROOT / "build" / app.stem)
        internal = app / "Contents" / "Frameworks"
        out = app / "Contents" / "Resources" / "THIRD_PARTY_LICENSES"
    else:
        internal = app / "_internal" if (app / "_internal").is_dir() else app
        out = app / "THIRD_PARTY_LICENSES"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    rows: list[tuple[str, str, str, list[str]]] = []  # (구성 요소, 버전, 라이선스, 파일들)

    # ---- 1) Qt / PySide6 / shiboken6 (Qt 판에만 — 웹 화면 판에는 Qt가 없다)
    if (internal / "PySide6").is_dir():
        qt = out / "Qt_PySide6"
        qt.mkdir()
        for f in ("Qt-NOTICE.txt", "LGPL-3.0.txt", "GPL-3.0.txt"):
            shutil.copy2(STATIC / f, qt / f)
        ver = ""
        try:
            ver = md.version("PySide6")
        except md.PackageNotFoundError:
            pass
        rows.append(("Qt / PySide6 / shiboken6", ver, "LGPL-3.0", [f"Qt_PySide6/{f}" for f in sorted(p.name for p in qt.iterdir())]))

    # ---- 1-1) 웹 화면 판: Microsoft Edge WebView2 (pywebview 가 함께 넣는 WebView2 로더 DLL)
    if (internal / "webview").is_dir() and not mac:
        wv = out / "Microsoft_WebView2"
        wv.mkdir()
        (wv / "NOTICE.txt").write_text(
            "Microsoft Edge WebView2 SDK (WebView2Loader.dll, Microsoft.Web.WebView2.*.dll)\n"
            "Copyright (C) Microsoft Corporation. Redistributed under the Microsoft Software License Terms\n"
            "for the WebView2 SDK: https://www.nuget.org/packages/Microsoft.Web.WebView2/ (License)\n"
            "The WebView2 Runtime itself is part of Windows (Microsoft Edge) and is not included.\n", encoding="utf-8")
        rows.append(("Microsoft Edge WebView2 SDK", "", "Microsoft Software License Terms", ["Microsoft_WebView2/NOTICE.txt"]))

    # ---- 2) 파이썬 패키지 (빌드에 실제로 들어간 것만)
    seen = set()
    for dist in sorted(md.distributions(), key=lambda d: (d.metadata.get("Name") or "").lower()):
        name = dist.metadata.get("Name") or ""
        key = name.lower()
        if not name or key in seen or key in SKIP or key.startswith(("pyside6", "shiboken6")):
            continue
        seen.add(key)
        is_pyinstaller = key == "pyinstaller"  # 부트로더가 exe 안에 들어감
        if not is_pyinstaller and not _bundled(internal, _top_levels(dist), pyz):
            continue
        files = [f for f in (dist.files or []) if LIC_RE.search(Path(str(f)).name)]
        d = out / _slug(name)
        d.mkdir(exist_ok=True)
        copied = []
        for f in files:
            src = Path(dist.locate_file(f))
            if src.is_file():
                dst = d / src.name
                if dst.exists():
                    dst = d / f"{src.parent.name}_{src.name}"
                shutil.copy2(src, dst)
                copied.append(f"{d.name}/{dst.name}")
        if not copied:  # 원문 파일이 없는 패키지는 메타데이터의 라이선스 문구라도 남긴다
            (d / "LICENSE.txt").write_text(f"{name} {dist.version}\nLicense: {_license_name(dist)}\n"
                                           f"{dist.metadata.get('License') or ''}\n", encoding="utf-8")
            copied.append(f"{d.name}/LICENSE.txt")
        label = name + (" (실행 파일 부트로더)" if is_pyinstaller else "")
        lic = "GPL-2.0+ 부트로더 예외 (만든 실행 파일은 자유 배포 가능)" if is_pyinstaller else _license_name(dist)
        rows.append((label, dist.version, lic, copied))

    # ---- 3) Python 본체 (Windows 판 LICENSE.txt 에 OpenSSL·zlib·libffi 등 동봉 라이브러리 고지 포함)
    py = out / "Python"
    py.mkdir()
    src = next((p for p in (Path(sys.base_prefix) / "LICENSE.txt", Path(sys.base_prefix) / "LICENSE") if p.exists()), None)
    shutil.copy2(src or STATIC / "PSF-2.0.txt", py / ("LICENSE.txt" if src else "PSF-2.0.txt"))
    rows.append(("Python", sys.version.split()[0], "PSF-2.0", [f"Python/{p.name}" for p in py.iterdir()]))

    # ---- 4) ExifTool
    vendor = internal / "vendor"
    if mac and not vendor.is_dir():
        vendor = app / "Contents" / "Resources" / "vendor"
    if vendor.is_dir() and any(vendor.rglob("exiftool*")):
        et = out / "ExifTool"
        et.mkdir()
        for f in ("ExifTool-NOTICE.txt", "Artistic-1.0-Perl.txt"):
            shutil.copy2(STATIC / f, et / f)
        for f in vendor.rglob("*"):
            if f.is_file() and LIC_RE.search(f.name) and f.stat().st_size < 400_000:
                shutil.copy2(f, et / _slug(f"{f.parent.name}_{f.name}"))
        rows.append(("ExifTool (+ Perl)", "", "Artistic-1.0-Perl 또는 GPL", [f"ExifTool/{p.name}" for p in sorted(et.iterdir())]))

    # ---- 목록
    lines = [
        "Still+ — 제3자 소프트웨어 라이선스 / Third-party software licenses",
        f"작성일 / Generated: {date.today().isoformat()}",
        "",
        "이 앱에는 아래 오픈소스 소프트웨어가 포함되어 있습니다. 각 소프트웨어의 저작권은 해당 저작자에게",
        "있으며, 각 라이선스 조건에 따라 배포됩니다." + (" Qt 관련 고지는 Qt_PySide6/Qt-NOTICE.txt 를 보세요."
                                                  if (out / "Qt_PySide6").is_dir() else ""),
        "This application includes the open-source software listed below, each distributed under its own license.",
        "",
    ]
    w = max(len(r[0]) for r in rows) + 2
    for comp, ver, lic, files in rows:
        lines.append(f"- {comp.ljust(w)}{ver.ljust(12)}{lic}")
        for f in files:
            lines.append(f"    {f}")
    (out / "README.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[라이선스] {len(rows)}개 구성 요소 → {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dist/StillPlus", sys.argv[2] if len(sys.argv) > 2 else None)
