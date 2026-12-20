"""Скрипт запуска Astra Browser (используется и PyInstaller'ом)."""
import sys

from astra_app.main import main

if __name__ == "__main__":
    sys.exit(main())
