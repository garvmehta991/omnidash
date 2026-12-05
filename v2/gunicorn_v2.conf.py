"""
OmniDash v2 Gunicorn + UvicornWorker Configuration.
Binds strictly to localhost + Tailscale IPv4 (`127.0.0.1` + Tailnet) with single ASGI worker.
"""

import os
import socket
import subprocess


def get_tailscale_ip():
    """Detect Tailscale IPv4 address for private mesh networking."""
    try:
        res = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=2)
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip().splitlines()[0].strip()
    except Exception:
        pass
    return None


def can_bind(ip_addr, p):
    """Check if an IP and port can be bound cleanly."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind((ip_addr, int(p)))
        s.close()
        return True
    except Exception:
        return False


port = os.environ.get("PORT", "5000")
host_env = os.environ.get("HOST", "").strip()
ts_ip = get_tailscale_ip()

if host_env and host_env != "0.0.0.0":
    bind = f"{host_env}:{port}"
elif ts_ip and can_bind(ts_ip, port):
    bind = [f"127.0.0.1:{port}", f"{ts_ip}:{port}"]
else:
    bind = f"127.0.0.1:{port}"

backlog = 2048
workers = int(os.environ.get("OMNIDASH_V2_WORKERS", "1"))
worker_class = "uvicorn.workers.UvicornWorker"
worker_connections = 1000
timeout = 60
graceful_timeout = 30
keepalive = 5

proc_name = "omnidash_v2_gunicorn"
accesslog = "-"
errorlog = "-"
loglevel = "info"
preload_app = False
