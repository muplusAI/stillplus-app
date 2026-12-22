"""새 버전 배포용 update.json 만들기 (메모+ 와 같은 형식, schema 1).

사용:
  python tools/make_update_json.py --dir release/0.4.1                 # 그 폴더의 배포 파일로
  python tools/make_update_json.py --dir release/0.4.1 --minimum 0.4.0 # 0.4.0 보다 낮으면 '꼭 업데이트'

- 버전: seoulstill/__init__.py 의 __version__ (--version 으로 바꿀 수 있음)
- 배포 파일 → 항목:  *-win-x64.zip → win-zip,  *-Setup.exe → win-setup,  *-mac-arm64.dmg → mac-arm64,  *-mac-x64.dmg → mac-x64
- 주소: https://github.com/muplusAI/stillplus-releases/releases/download/v<버전>/<파일 이름>  (릴리스를 먼저 올림)
- 바뀐 점: packaging/notes/<버전>.ko.txt · <버전>.en.txt  (없으면 CHANGELOG 를 보고 직접 써 넣기)
- 결과: <dir>/update.json → stillplus-releases 저장소 맨 위에 올리면 GitHub Pages 로 배포됨 (항상 마지막에)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "muplusAI/stillplus-releases"
KEYS = [(re.compile(r"-win-x64\.zip$"), "win-zip"), (re.compile(r"-Setup\.exe$", re.I), "win-setup"),
        (re.compile(r"-mac-arm64\.(dmg|zip)$"), "mac-arm64"), (re.compile(r"-mac-x64\.(dmg|zip)$"), "mac-x64")]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def version() -> str:
    m = re.search(r'__version__\s*=\s*"([^"]+)"', (ROOT / "seoulstill" / "__init__.py").read_text(encoding="utf-8"))
    return m.group(1) if m else ""


def build(folder: Path, ver: str, minimum: str | None = None, moved_to: str | None = None) -> dict:
    base = f"https://github.com/{REPO}/releases/download/v{ver}/"
    downloads = {}
    for f in sorted(folder.iterdir()):
        if not f.is_file() or ver not in f.name:
            continue
        for rx, key in KEYS:
            if rx.search(f.name):
                downloads[key] = {"url": base + f.name, "sha256": sha256(f)}
    notes = {}
    for lang in ("ko", "en"):
        n = ROOT / "packaging" / "notes" / f"{ver}.{lang}.txt"
        if n.exists():
            notes[lang] = n.read_text(encoding="utf-8").strip()
    return {"schema": 1,
            "latest": {"version": ver, "date": date.today().isoformat(), "notes": notes,
                       "page": f"https://github.com/{REPO}/releases/tag/v{ver}", "downloads": downloads},
            "minimumVersion": minimum, "movedTo": moved_to}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True, help="배포 파일이 있는 폴더")
    ap.add_argument("--version", default=None)
    ap.add_argument("--minimum", default=None, help="이보다 낮으면 꼭 업데이트")
    ap.add_argument("--moved-to", default=None, help="다음부터 읽을 update.json 주소 (https)")
    a = ap.parse_args(argv)
    folder, ver = Path(a.dir), a.version or version()
    data = build(folder, ver, a.minimum, a.moved_to)
    if not data["latest"]["downloads"]:
        print(f"[실패] {folder} 에 {ver} 배포 파일(-win-x64.zip / -mac-arm64.dmg)이 없어요")
        return 1
    if not data["latest"]["notes"]:
        print(f"[안내] packaging/notes/{ver}.ko.txt · .en.txt 가 없어 '바뀐 점'이 비어요")
    out = folder / "update.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[완료] {out}  ({', '.join(data['latest']['downloads'])})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
