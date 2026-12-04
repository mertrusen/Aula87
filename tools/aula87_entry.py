"""PyInstaller giriş noktası: paketlenmiş Aula87.exe buradan başlar (`python -m aula87` ile aynı)."""
import sys

from aula87.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
