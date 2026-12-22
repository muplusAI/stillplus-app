"""판 구분 — Pro 기능(네거 변환 · 5단계 업로드 · 촬영 메모 · 동기화 · 계정/구독)을 켜고 끄는 한 곳.

지금은 무료 기능(1~4단계)만 낸다 (기본값 끔). 코드는 그대로 두고 여기서 끈다.
켜려면 PRO_ENABLED 기본값을 켬으로 바꾸고 build.bat 에서 업로드 부품 제외를 없앤다 (문서 12 참고).
개발 중에는 환경 변수 STILLPLUS_PRO=1 로 잠깐 켜 볼 수 있다 (빌드한 exe 에는 업로드 부품이 빠져 있어 안 켜짐).

※ 기능이 켜져 있는 것과 '돈을 내야 쓸 수 있는 것'은 다르다. 잠금(라이선스 확인)은
  pro/license.py 의 ENFORCE 가 정한다 — 판매 전에는 False 라서 Pro 기능이 모두 열려 있다.
"""
import importlib.util

from .paths import env

# Pro 코드(seoulstill/pro)가 있는지 — 공개 저장소 · 무료판 빌드에는 없다
PRO_AVAILABLE: bool = importlib.util.find_spec("seoulstill.pro") is not None
PRO_ENABLED: bool = PRO_AVAILABLE and env("PRO") == "1"

# Pro 기능의 서버 API 이름 앞부분 (PRO_ENABLED 가 False 일 때 막는다)
PRO_API_PREFIXES = ("up_", "neg_", "memo_", "lic_")
