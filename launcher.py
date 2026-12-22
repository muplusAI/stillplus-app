"""PyInstaller 빌드용 시작 파일 (python -m seoulstill 과 같음)."""
import sys

from seoulstill.web.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
