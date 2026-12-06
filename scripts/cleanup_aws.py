"""Wrapper delegating to root cleanup_aws.py safe manifest-driven cleanup."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from cleanup_aws import cleanup_aws, main  # noqa: E402,F401

if __name__ == "__main__":
    main()
