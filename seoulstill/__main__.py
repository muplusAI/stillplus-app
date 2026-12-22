"""python -m seoulstill [폴더] — 앱 실행 (웹 화면 판, seoulstill.web 과 같음)."""
import sys

from .web.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
