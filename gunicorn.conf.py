"""
OmniDash Gunicorn Configuration
High-concurrency gthread worker configuration for Ubuntu / Linux Kiosk.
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
    """Check if an IP and port can be bound without conflicting with existing proxies."""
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

# Private Tailscale + Localhost Binding Only (Hidden from public LAN & Internet):
if host_env and host_env != "0.0.0.0":
    bind = f"{host_env}:{port}"
elif ts_ip and can_bind(ts_ip, port):
    bind = [f"127.0.0.1:{port}", f"{ts_ip}:{port}"]
else:
    bind = f"127.0.0.1:{port}"

backlog = 2048

# Worker processes & threading model (single worker for 100% unified in-memory cache, multi-threaded)
workers = int(os.environ.get("GUNICORN_WORKERS", 1))
threads = int(os.environ.get("GUNICORN_THREADS", 6))
worker_class = "gthread"
worker_connections = 1000
timeout = 30
keepalive = 5

# Process naming & logging
proc_name = "omnidash_gunicorn"
accesslog = "-"
errorlog = "-"
loglevel = "info"

preload_app = True
max_requests = 1000
max_requests_jitter = 50
reload = os.environ.get("GUNICORN_RELOAD", "0") == "1"

def post_fork(server, worker):
    """Called immediately after a worker has been forked to ensure clean SQLite state."""
    try:
        from backend.services.db import init_db
        init_db()
    except Exception:
        pass

