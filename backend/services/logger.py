"""Structured CloudWatch-compatible logger for AVLGI."""

import json
import sys
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from backend.config import settings


def log_event(
    level: str,
    service: str,
    action: str,
    message: str,
    actor_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "level": level.upper(),
        "service": service,
        "action": action,
        "message": message,
        "mode": settings.APP_MODE,
        "actor_id": actor_id,
        "metadata": metadata or {},
    }
    line = json.dumps(entry, default=str)
    print(line, file=sys.stderr if level.upper() == "ERROR" else sys.stdout, flush=True)

    if not settings.is_aws:
        try:
            settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
            log_file = settings.DATA_DIR / "local_logs.jsonl"
            with log_file.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass
    return entry
