"""python -m attention run | status | cards, from the repository folder: see service.py.

The autostart runs this folder itself (pythonw.exe <repository>\\attention run). Then Python puts this
folder on the import path instead of the repository, so the repository goes there first."""
import os
import sys

if not __package__:
    sys.path[0] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from attention.service import main  # noqa: E402

sys.exit(main(sys.argv))
