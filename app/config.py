"""Runtime configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    app_name: str = "Atithi OS — Healthcare Edition (V1)"
    #: How often the background worker checks for SLA breaches.
    sla_sweep_interval_seconds: int = _int_env("SLA_SWEEP_INTERVAL_SECONDS", 15)
    seed_demo_data: bool = os.environ.get("SEED_DEMO_DATA", "1") == "1"


settings = Settings()
