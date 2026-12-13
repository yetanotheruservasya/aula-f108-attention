"""python -m attention run | status | cards, from the repository folder: see service.py.

The autostart runs this folder itself (pythonw.exe <repository>\\attention run). Then Python puts this
folder on the import path instead of the repository, so the repository takes its place. Run as a file under
-P (or PYTHONSAFEPATH) this folder is not there at all, and the repository goes in front."""
import os
import sys

if not __package__:
    here = os.path.dirname(os.path.abspath(__file__))
    if sys.path and os.path.normcase(os.path.abspath(sys.path[0])) == os.path.normcase(here):
        sys.path[0] = os.path.dirname(here)
    else:
        sys.path.insert(0, os.path.dirname(here))

from attention.service import main  # noqa: E402

sys.exit(main(sys.argv))
