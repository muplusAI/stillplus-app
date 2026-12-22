"""ExifTool 연동.

EXIF 읽기/쓰기는 직접 구현하지 않고 ExifTool(https://exiftool.org)을 호출한다.
찾는 순서: 환경변수 STILLPLUS_EXIFTOOL → 프로젝트 vendor/ 폴더 → PATH.
인자는 UTF-8 인자파일(-@)로 넘겨 Windows 한글 경로 문제를 피한다.

속도: ExifTool(Perl)을 부를 때마다 새로 띄우면 한 번에 0.3~0.5초가 든다.
그래서 처음 한 번만 띄워 두고(-stay_open) 표준 입력으로 명령을 계속 보낸다.
상시 실행이 실패하면 예전처럼 한 번씩 띄우는 방식으로 자동으로 돌아간다.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import atexit
import queue
from pathlib import Path

from .. import paths as _paths
from ..i18n import tr

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ExifToolNotFound(RuntimeError):
    pass


def find_exiftool() -> str | None:
    env = _paths.env("EXIFTOOL")
    if env and Path(env).exists():
        return env
    exe = "exiftool.exe" if sys.platform == "win32" else "exiftool"
    roots = [PROJECT_ROOT]
    if getattr(sys, "frozen", False):  # PyInstaller로 빌드된 실행 파일
        roots = [Path(getattr(sys, "_MEIPASS", "")), Path(sys.executable).resolve().parent]
    for root in roots:
        for cand in (root / "vendor" / exe, root / "vendor" / "exiftool" / exe, root / exe):
            if cand.is_file():          # Mac 은 vendor/exiftool/ 이 폴더(펄 배포판)라 파일만 본다
                return str(cand)
    return shutil.which("exiftool") or (shutil.which("exiftool.exe") if sys.platform == "win32" else None)


_FLAGS = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def command(exe: str) -> list[str]:
    """ExifTool 실행 명령. Mac · Linux 에 같이 넣은 펄 배포판(vendor/exiftool/exiftool)은 실행 권한이
    빠질 수 있으니 시스템 perl 로 직접 돌린다 (macOS 에는 /usr/bin/perl 이 들어 있음)."""
    if sys.platform != "win32":
        try:
            with open(exe, "rb") as f:
                first = f.readline(200)
            if first.startswith(b"#!") and b"perl" in first:
                return [shutil.which("perl") or "/usr/bin/perl", exe]
        except OSError:
            pass
    return [exe]
_JOB = None


def _die_with_app(proc: subprocess.Popen) -> None:
    """Windows: 앱이 갑자기 꺼져도 띄워 둔 ExifTool(과 그 안의 perl)이 남지 않게 '작업 개체'에 묶는다.
    앱 프로세스가 끝나 핸들이 닫히면 Windows 가 묶인 프로세스를 모두 끝낸다 (KILL_ON_JOB_CLOSE).
    남은 ExifTool 이 파일을 잡고 있으면 다시 빌드할 때 dist 폴더를 지우지 못한다."""
    global _JOB
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        if _JOB is None:
            class Basic(ctypes.Structure):
                _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                            ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                            ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                            ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                            ("SchedulingClass", wintypes.DWORD)]

            class Extended(ctypes.Structure):
                _fields_ = [("Basic", Basic), ("Io", ctypes.c_ulonglong * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                            ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                            ("PeakJobMemoryUsed", ctypes.c_size_t)]
            job = k32.CreateJobObjectW(None, None)
            info = Extended()
            info.Basic.LimitFlags = 0x2000          # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not job or not k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
                return
            _JOB = job
        k32.AssignProcessToJobObject(_JOB, int(proc._handle))
    except Exception:  # noqa: BLE001 - 못 묶어도 ExifTool 은 그대로 쓴다
        pass


class _Session:
    """-stay_open 으로 띄워 둔 ExifTool 하나. 명령마다 {readyN} 표시가 나올 때까지 읽는다."""
    TIMEOUT = 300  # 한 명령 최대 대기(초) — 큰 TIFF 여러 장 쓰기도 넉넉하게

    def __init__(self, exe: str):
        self.proc = subprocess.Popen([*command(exe), "-stay_open", "True", "-@", "-"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_FLAGS)
        _die_with_app(self.proc)
        self.n = 0
        self.out: queue.Queue = queue.Queue()
        self.err: queue.Queue = queue.Queue()
        for stream, q in ((self.proc.stdout, self.out), (self.proc.stderr, self.err)):
            threading.Thread(target=self._pump, args=(stream, q), daemon=True).start()

    @staticmethod
    def _pump(stream, q):
        for line in iter(stream.readline, b""):
            q.put(line)
        q.put(None)  # 프로세스가 끝남

    def alive(self) -> bool:
        return self.proc.poll() is None

    def _until(self, q: queue.Queue, marker: bytes) -> bytes:
        buf = []
        while True:
            line = q.get(timeout=self.TIMEOUT)
            if line is None:
                raise BrokenPipeError("exiftool exited")
            if line.strip() == marker:
                return b"".join(buf)
            buf.append(line)

    def execute(self, args: list[str]) -> tuple[str, str]:
        self.n += 1
        mark = f"{{ready{self.n}}}"
        lines = ["-charset", "filename=utf8", *args, "-echo4", mark, f"-execute{self.n}"]
        self.proc.stdin.write(("\n".join(lines) + "\n").encode("utf-8"))
        self.proc.stdin.flush()
        out = self._until(self.out, mark.encode())
        err = self._until(self.err, mark.encode())
        return out.decode("utf-8", errors="replace"), err.decode("utf-8", errors="replace")

    def close(self):
        try:
            if self.alive():
                self.proc.stdin.write(b"-stay_open\nFalse\n")
                self.proc.stdin.flush()
                self.proc.wait(timeout=3)
        except Exception:  # noqa: BLE001
            pass
        if self.alive():
            self.proc.kill()


class ExifTool:
    def __init__(self, exe: str | None = None, stay_open: bool = True):
        self.exe = exe or find_exiftool()
        if not self.exe:
            raise ExifToolNotFound(
                tr("ExifTool을 찾지 못했습니다. https://exiftool.org 에서 받아 vendor 폴더에 넣거나 PATH에 추가하세요.")
            )
        self.stay_open = stay_open
        self._session: _Session | None = None
        self._lock = threading.Lock()   # 화면과 쓰기 작업(뒤쪽 스레드)이 동시에 불러도 순서대로
        self.last_error = ""
        atexit.register(self.close)

    def close(self) -> None:
        if self._session:
            self._session.close()
            self._session = None

    def _run(self, args: list[str]) -> str:
        if self.stay_open:
            with self._lock:
                try:
                    if self._session is None or not self._session.alive():
                        self._session = _Session(self.exe)
                    out, err = self._session.execute(args)
                    self.last_error = err.strip()
                    return out
                except (OSError, queue.Empty, ValueError):
                    # 상시 실행이 안 되면 이번 명령부터 한 번씩 띄우는 방식으로
                    self.close()
                    self.stay_open = False
        return self._run_once(args)

    def _run_once(self, args: list[str]) -> str:
        # 인자를 UTF-8 파일로 전달 (한글 경로 안전)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".args", delete=False) as f:
            f.write("\n".join(["-charset", "filename=utf8", *args]))
            argfile = f.name
        try:
            proc = subprocess.run([*command(self.exe), "-@", argfile], capture_output=True, creationflags=_FLAGS)
        finally:
            os.unlink(argfile)
        out = proc.stdout.decode("utf-8", errors="replace")
        err = proc.stderr.decode("utf-8", errors="replace")
        self.last_error = err.strip()
        if proc.returncode not in (0, 1):  # 1 = 일부 파일 오류 (읽기에서는 나머지 결과를 그대로 씀)
            raise RuntimeError(err or out)
        return out

    def version(self) -> str:
        return self._run(["-ver"]).strip()

    def read(self, paths: list[str | Path]) -> list[dict]:
        if not paths:
            return []
        out = self._run(["-json", *map(str, paths)])
        return json.loads(out or "[]")

    def copy_tags(self, src: str | Path, dst: str | Path) -> str:
        """내보낸 파일(dst)에 원본(src)의 메타데이터를 복사 (리사이즈로 사라진 EXIF 복구)."""
        return self._run(["-TagsFromFile", str(src), "-all:all", "-overwrite_original", str(dst)])

    def read_values(self, paths: list[str | Path], tags: list[str]) -> dict[str, dict[str, object]]:
        """쓰기 전에 지금 값을 읽어 둔다 (되돌리기용). {경로: {태그: 값 또는 None(없음)}}
        -n 으로 숫자는 원래 값 그대로 읽어 다시 쓸 때 바뀌지 않게 한다."""
        if not paths or not tags:
            return {}
        out = self._run(["-json", "-n", *[f"-{t}" for t in tags], *map(str, paths)])
        rows = json.loads(out or "[]")
        got = {}
        for row in rows:
            src = str(Path(row.get("SourceFile", "")).resolve()).lower()
            got[src] = {t: row.get(t.split(":")[-1]) for t in tags}
        return {str(p): got.get(str(Path(p).resolve()).lower(), {t: None for t in tags}) for p in paths}

    def restore(self, path: str | Path, old: dict[str, object]) -> str:
        """read_values 로 남긴 값으로 되돌린다. 없던 태그(None)는 지운다. 바뀐 게 없어도 오류로 보지 않는다."""
        if not old:
            return ""
        args = [f"-{k}={'' if v is None else v}" for k, v in old.items()]
        out = self._run(["-n", *args, "-overwrite_original", str(path)])
        import re
        if not re.search(r"\d+ image files? (updated|unchanged)", out):
            raise RuntimeError((self.last_error or out).strip()[:300])
        return out

    def write(self, paths: list[str | Path], tags: dict[str, object], backup: bool = True) -> str:
        """tags를 paths 전체에 쓴다. backup=True면 ExifTool이 *_original 백업을 남긴다."""
        if not paths or not tags:
            return ""
        if backup:
            for p in paths:
                backup_original(p)
        # ExifTool의 "파일명_original" 백업은 쓰지 않는다 (백업은 _original 폴더로 직접)
        args: list[str] = [f"-{k}={v}" for k, v in tags.items()]
        args.append("-overwrite_original")
        args += [str(p) for p in paths]
        out = self._run(args)
        # ExifTool은 파일 오류도 종료 코드 1로 알려 주므로, 실제로 고쳐진 파일 수로 성공을 판단
        import re
        m = re.search(r"(\d+) image files? updated", out)
        updated = int(m.group(1)) if m else 0
        if updated < len(paths):
            errs = [l.strip() for l in self.last_error.splitlines() if l.strip().startswith("Error")]
            raise RuntimeError(errs[0] if errs else (self.last_error or out).strip()[:300])
        return out


BACKUP_DIR = "_original"


def backup_original(path: str | Path) -> Path | None:
    """같은 폴더의 _original 폴더에 원본을 같은 이름으로 복사.
    이미 백업이 있으면 덮어쓰지 않는다 (처음 원본을 지키기 위해).
    예전 방식의 'IMG.jpg_original' 파일이 옆에 있으면 그것을 _original 폴더로 옮겨 정리한다."""
    path = Path(path)
    folder = path.parent / BACKUP_DIR
    dst = folder / path.name
    legacy = path.with_name(path.name + "_original")
    if dst.exists():
        return None
    folder.mkdir(exist_ok=True)
    if legacy.exists():
        shutil.move(str(legacy), str(dst))
    else:
        shutil.copy2(path, dst)
    return dst
