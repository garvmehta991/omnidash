"""
System Vitals Service
Reads Linux /proc filesystem for CPU, RAM utilization, and system uptime.
Provides high-efficiency, thread-safe caching to avoid repeated blocking I/O.
"""

import time
import threading
from typing import Dict, Any

_cache_lock = threading.Lock()
_last_vitals_time = 0.0
_cached_vitals: Dict[str, Any] = {
    "cpu_percent": 0.0,
    "memory": {"used_gb": 0.0, "total_gb": 0.0, "percent": 0.0},
    "uptime": "0m",
    "status": "Active",
}
_cpu_state = {"last_total": 0.0, "last_idle": 0.0, "usage": 0.0}


def get_system_vitals(max_cache_age_secs: float = 1.0) -> Dict[str, Any]:
    """
    Returns current Linux system vitals (CPU %, RAM used/total, Server uptime).
    Uses a 1-second cache to prevent excessive blocking disk reads on rapid calls.
    """
    global _last_vitals_time, _cached_vitals

    now = time.time()
    with _cache_lock:
        if now - _last_vitals_time < max_cache_age_secs and _cached_vitals["uptime"] != "0m":
            return _cached_vitals

        # 1. CPU Usage: compare with previous sample, zero blocking sleep
        try:
            with open("/proc/stat", "r", encoding="utf-8") as f:
                line = f.readline()
            fields = [float(x) for x in line.strip().split()[1:8]]
            idle = fields[3] + fields[4]
            total = sum(fields)
            last_idle = _cpu_state.get("last_idle", 0.0)
            last_total = _cpu_state.get("last_total", 0.0)

            idle_delta = idle - last_idle
            total_delta = total - last_total
            if total_delta > 0 and last_total > 0:
                _cpu_state["usage"] = max(0.0, min(100.0, (1.0 - idle_delta / total_delta) * 100))

            _cpu_state["last_idle"] = idle
            _cpu_state["last_total"] = total
        except Exception:
            pass

        # 2. RAM Memory: parse only required fields from /proc/meminfo
        mem_info = {"used_gb": 0.0, "total_gb": 0.0, "percent": 0.0}
        try:
            total_kb, avail_kb = 0, 0
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        total_kb = int(line.split()[1])
                    elif line.startswith("MemAvailable:"):
                        avail_kb = int(line.split()[1])
                    if total_kb and avail_kb:
                        break
            used_kb = total_kb - avail_kb
            total_gb = round(total_kb / (1024 * 1024), 1)
            used_gb = round(used_kb / (1024 * 1024), 1)
            pct = round((used_kb / total_kb) * 100, 1) if total_kb else 0.0
            mem_info = {"used_gb": used_gb, "total_gb": total_gb, "percent": pct}
        except Exception:
            pass

        # 3. Uptime
        uptime_str = "0m"
        try:
            with open("/proc/uptime", "r", encoding="utf-8") as f:
                uptime_sec = float(f.readline().split()[0])
            days = int(uptime_sec // 86400)
            hours = int((uptime_sec % 86400) // 3600)
            mins = int((uptime_sec % 3600) // 60)
            if days > 0:
                uptime_str = f"{days}d {hours}h"
            elif hours > 0:
                uptime_str = f"{hours}h {mins}m"
            else:
                uptime_str = f"{mins}m"
        except Exception:
            pass

        result = {
            "cpu_percent": round(_cpu_state["usage"], 1),
            "memory": mem_info,
            "uptime": uptime_str,
            "status": "Active",
        }

        _cached_vitals = result
        _last_vitals_time = now
        return result
