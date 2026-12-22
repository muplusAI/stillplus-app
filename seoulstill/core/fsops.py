"""파일 이름 바꾸기 · 옮기기를 Windows 에서 안전하게.

Windows 는 다른 프로그램이 잠깐 열어 둔 파일(백신 검사, 검색 색인, 미리보기, 최근 폴더 썸네일 만들기 등)을
바꾸거나 옮기지 못하게 막는다 (WinError 32 · 5). 대부분 순간이라 조금 기다렸다 다시 하면 된다.
"""
from __future__ import annotations

import time

WAITS = (0.05, 0.1, 0.2, 0.4, 0.8, 1.2)    # 모두 합쳐 약 2.75초


def retry(fn, *args, **kwargs):
    """fn(*args) — '다른 프로세스가 사용 중'이면 잠깐씩 기다리며 다시 시도. 끝까지 안 되면 그 오류를 그대로."""
    for wait in WAITS:
        try:
            return fn(*args, **kwargs)
        except PermissionError as e:
            if getattr(e, "winerror", None) not in (5, 32, 33):   # Windows 의 '사용 중'만 (권한 없음 등은 바로 오류)
                raise
            time.sleep(wait)
    return fn(*args, **kwargs)
