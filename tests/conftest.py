"""Pytest config for the unit suite.

We intentionally keep the unit tests dependency-light: they exercise the
pure-Python merge / normalisation helpers without needing LNbits installed.
The extension's `__init__.py` imports LNbits-specific modules that are
unavailable in the unit-test environment, so we stop pytest from descending
into the project root during collection.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Importable extension modules sit one level up.
_repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_repo_root))

# Tell pytest to ignore the package-level `__init__.py` (and anything else at
# the repo root) during collection.
collect_ignore_glob = ["../*.py", "../templates/*", "../static/*"]
