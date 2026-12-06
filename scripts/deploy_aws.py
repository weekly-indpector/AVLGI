"""Wrapper delegating to root deploy_aws.py orchestrator."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from deploy_aws import deploy, main  # noqa: E402,F401

if __name__ == "__main__":
    main()
