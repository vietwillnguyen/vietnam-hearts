"""Tests for the scripts in inbox/, which run with inbox-core installed.

They are not part of the app's suite under tests/, whose environment has no
inbox-core. Run them through inbox/ic, from the repository root:

    inbox/ic --with pytest python -m pytest inbox/tests -q
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
