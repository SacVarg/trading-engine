"""Persist selected market data provider without storing provider secrets in the APK."""
from __future__ import annotations
import json
import os
from pathlib import Path

CONFIG_PATH = Path(os.getenv("DATA_CACHE_DIR", ".cache")) / "provider.json"
ALLOWED = {"free_yahoo", "kite", "upstox"}

def get_active_provider() -> str:
    try:
        value = json.loads(CONFIG_PATH.read_text(encoding="utf-8")).get("active", "free_yahoo")
        return value if value in ALLOWED else "free_yahoo"
    except (OSError, ValueError, AttributeError):
        return os.getenv("ACTIVE_MARKET_PROVIDER", "free_yahoo")

def set_active_provider(value: str) -> str:
    value = value.strip().lower()
    if value not in ALLOWED:
        raise ValueError(f"Unsupported provider: {value}")
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps({"active": value}), encoding="utf-8")
    return value
