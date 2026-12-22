"""앱 전체 작업 기록 (되돌리기).

파일을 실제로 바꾸는 작업을 단계와 상관없이 한 줄로 쌓는다.
  1 EXIF 쓰기      — 쓰기 전 태그 값을 남겨 두었다가 되돌릴 때 다시 쓴다 (_original 백업이 없어도 됨)
  2 이름 변경      — (새 경로, 원래 경로) 짝으로 되돌림
  2 폴더 이동      — 〃
  2 폴더 복사      — 복사해 만든 파일을 지움
  4 내보내기       — 만든 파일을 지움
  5 업로드         — 되돌릴 수 없음 (기록만)
3 보정은 원본을 바꾸지 않으므로 기록하지 않는다.

기록은 롤 폴더의 .stillplus.json 'history' 에 저장되어, 앱을 다시 켜도 그 폴더를 열면 이어진다.
되돌리기는 가장 최근의 '되돌릴 수 있는' 작업부터 하나씩 (순서가 섞여 파일이 꼬이지 않게).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

KINDS = {"exif": 1, "rename": 2, "move": 2, "copy": 2, "export": 4, "upload": 5}
UNDOABLE = {"exif", "rename", "move", "copy", "export"}
MAX_ENTRIES = 200


@dataclass
class Entry:
    kind: str                      # exif | rename | move | copy | export | upload
    text: str                      # "이름 변경 · 36장"
    data: list = field(default_factory=list)   # 되돌리기 정보 (JSON으로 저장 가능한 값만)
    at: str = ""                   # "2026-10-20T14:02:11"
    undone: bool = False
    title: str = ""                # 화면 첫 줄 "이름 바꾸기" (예전 기록은 비어 있음 → text 를 씀)
    detail: str = ""               # 화면 둘째 줄 "D:\\Scan\\2026-04 → D:\\Film\\2026\\04"
    count: int = 0                 # 오른쪽 끝 "15장" (0 이면 안 보임)

    @property
    def step(self) -> int:
        return KINDS.get(self.kind, 0)

    @property
    def undoable(self) -> bool:
        return self.kind in UNDOABLE and not self.undone

    @property
    def time(self) -> str:
        try:
            return datetime.fromisoformat(self.at).strftime("%m-%d %H:%M")
        except ValueError:
            return ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Entry":
        return cls(kind=str(d.get("kind", "")), text=str(d.get("text", "")), data=list(d.get("data") or []),
                   at=str(d.get("at", "")), undone=bool(d.get("undone", False)),
                   title=str(d.get("title") or ""), detail=str(d.get("detail") or ""),
                   count=int(d.get("count") or 0) if str(d.get("count") or 0).isdigit() else 0)


def make(kind: str, text: str, data: list | None = None, now: datetime | None = None,
         title: str = "", detail: str = "", count: int = 0) -> Entry:
    return Entry(kind, text, data or [], (now or datetime.now()).isoformat(timespec="seconds"),
                 title=title, detail=detail, count=count)


def pairs(journal: list[tuple[Path, Path]]) -> list[list[str]]:
    """(새 경로, 원래 경로) 목록 → JSON용 [[새, 원래], ...]"""
    return [[str(new), str(old)] for new, old in journal]


def last_undoable(entries: list[Entry]) -> Entry | None:
    for e in reversed(entries):
        if e.undoable:
            return e
    return None


# ---------------------------------------------------------------- 저장 (롤 폴더 사이드카)
def load(folder: Path) -> list[Entry]:
    from . import sidecar
    return [Entry.from_dict(d) for d in sidecar.read_doc(folder).get("history", [])]


def save(folder: Path, entries: list[Entry]) -> None:
    from . import sidecar
    sidecar.set_key(folder, "history", [e.to_dict() for e in entries[-MAX_ENTRIES:]])


# ---------------------------------------------------------------- 되돌리기
def undo(entry: Entry, exiftool=None) -> dict[str, str]:
    """entry 를 되돌린다. 사진 경로가 바뀌었으면 {지금 경로: 되돌린 경로} 를 돌려준다 (앱 상태 맞추기용).
    실패하면 RuntimeError."""
    if not entry.undoable:
        raise RuntimeError("cannot undo")
    moved: dict[str, str] = {}
    if entry.kind in ("rename", "move"):
        from . import organize, rename
        back = [(Path(new), Path(old)) for new, old in entry.data]
        if entry.kind == "rename":
            rename.apply_renames([rename.RenamePlan(new, old) for new, old in back])
        else:
            organize.apply_moves([organize.MovePlan(new, old) for new, old in back])
        moved = {str(new): str(old) for new, old in back}
    elif entry.kind in ("copy", "export"):
        parents = set()
        for item in entry.data:
            p = Path(item[0] if isinstance(item, (list, tuple)) else item)
            p.unlink(missing_ok=True)
            parents.add(p.parent)
        for d in sorted(parents, key=lambda x: len(x.parts), reverse=True):   # 비게 된 폴더(_web 등)도 정리
            try:
                d.rmdir()
            except OSError:
                pass
    elif entry.kind == "exif":
        if exiftool is None:
            raise RuntimeError("ExifTool")
        errors = []
        for item in entry.data:
            try:
                exiftool.restore(item["path"], item["old"])
            except Exception as e:  # noqa: BLE001
                errors.append(f"{Path(item['path']).name}: {e}")
        if errors:
            raise RuntimeError("\n".join(errors[:5]))
    entry.undone = True
    return moved
