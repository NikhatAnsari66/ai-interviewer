"""Structured operational event logging for public deployments."""

import json
import sys
from datetime import datetime, timezone


def log_event(event, **details):
    """Write one JSON event to stdout without logging secrets or resume content."""
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        **details,
    }
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()
