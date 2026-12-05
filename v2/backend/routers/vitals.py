"""
OmniDash v2 Vitals Router.
Reads native Linux /proc filesystem for CPU, RAM, and uptime with zero external dependencies.
"""

from fastapi import APIRouter
from v2.backend.services.vitals import get_system_vitals
from v2.backend.core.timeutil import now_ist_iso
from v2.backend.core.storage import vault_supervisor

router = APIRouter(prefix="/api/v2", tags=["vitals"])


@router.get("/vitals")
async def get_vitals():
    raw_vitals = get_system_vitals()
    tier = await vault_supervisor.check_tier_health()

    return {
        "status": "healthy",
        "timestamp": now_ist_iso(),
        "cpu": {
            "percent": raw_vitals.get("cpu_percent", 0.0),
        },
        "memory": raw_vitals.get("memory", {}),
        "uptime": {
            "formatted": raw_vitals.get("uptime", "0m"),
        },
        "storage": {
            "tier": tier.value,
            "external_path": str(vault_supervisor.ext_path),
            "local_path": str(vault_supervisor.local_path),
        }
    }
