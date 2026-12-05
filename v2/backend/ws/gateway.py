"""
OmniDash v2 Multiplexed WebSocket Gateway.
Provides ultra-low latency real-time telemetry over RFC 6455.
Channels supported: 'vitals', 'contests', 'timer', 'vault'.
"""

import asyncio
import json
import logging
import time
from typing import Dict, Set
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from v2.backend.services.vitals import get_system_vitals
from v2.backend.core.timeutil import now_ist_iso
from v2.backend.core.storage import vault_supervisor

logger = logging.getLogger("omnidash.v2.ws")
router = APIRouter()


class WebSocketHub:
    def __init__(self):
        # Maps channel name -> Set of connected WebSockets
        self.channel_subscribers: Dict[str, Set[WebSocket]] = {
            "vitals": set(),
            "contests": set(),
            "timer": set(),
            "vault": set(),
            "all": set(),
        }
        self.all_connections: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.all_connections.add(ws)
        # Default subscriptions
        self.channel_subscribers["vitals"].add(ws)
        self.channel_subscribers["all"].add(ws)

    def disconnect(self, ws: WebSocket):
        self.all_connections.discard(ws)
        for subs in self.channel_subscribers.values():
            subs.discard(ws)

    def subscribe(self, ws: WebSocket, channels: list):
        for ch in channels:
            if ch in self.channel_subscribers:
                self.channel_subscribers[ch].add(ws)

    def unsubscribe(self, ws: WebSocket, channels: list):
        for ch in channels:
            if ch in self.channel_subscribers:
                self.channel_subscribers[ch].discard(ws)

    async def broadcast_to_channel(self, channel: str, message: dict):
        subscribers = list(self.channel_subscribers.get(channel, set()))
        if not subscribers:
            return

        payload = json.dumps(message)
        dead = []
        for ws in subscribers:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)

        for ws in dead:
            self.disconnect(ws)

    async def get_system_vitals_telemetry(self) -> dict:
        raw = get_system_vitals()
        tier = await vault_supervisor.check_tier_health()

        return {
            "type": "telemetry",
            "channel": "vitals",
            "timestamp": now_ist_iso(),
            "data": {
                "cpu_percent": raw.get("cpu_percent", 0.0),
                "ram_percent": raw.get("memory", {}).get("percent", 0.0),
                "ram_used_gb": raw.get("memory", {}).get("used_gb", 0.0),
                "ram_total_gb": raw.get("memory", {}).get("total_gb", 0.0),
                "uptime": raw.get("uptime", "0m"),
                "vault_tier": tier.value,
            }
        }


hub = WebSocketHub()


async def background_telemetry_broadcaster():
    """Pushes vitals telemetry to subscribed clients every 2 seconds."""
    while True:
        try:
            if hub.channel_subscribers["vitals"]:
                vitals = await hub.get_system_vitals_telemetry()
                await hub.broadcast_to_channel("vitals", vitals)
        except Exception as e:
            logger.debug(f"Telemetry broadcast error: {e}")
        await asyncio.sleep(2.0)


@router.websocket("/ws/live")
async def websocket_live_endpoint(websocket: WebSocket):
    await hub.connect(websocket)
    # Immediately send current vitals on connect
    init_vitals = await hub.get_system_vitals_telemetry()
    await websocket.send_text(json.dumps(init_vitals))

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except Exception:
                continue

            action = msg.get("action")
            if action == "subscribe":
                channels = msg.get("channels", [])
                hub.subscribe(websocket, channels)
                await websocket.send_text(json.dumps({
                    "type": "ack",
                    "action": "subscribe",
                    "channels": channels
                }))
            elif action == "unsubscribe":
                channels = msg.get("channels", [])
                hub.unsubscribe(websocket, channels)
                await websocket.send_text(json.dumps({
                    "type": "ack",
                    "action": "unsubscribe",
                    "channels": channels
                }))
            elif action == "ping":
                # Microsecond ping-pong benchmark
                await websocket.send_text(json.dumps({
                    "type": "pong",
                    "client_ts": msg.get("ts"),
                    "server_ts": time.time()
                }))
    except WebSocketDisconnect:
        hub.disconnect(websocket)
    except Exception as e:
        logger.debug(f"WebSocket client error: {e}")
        hub.disconnect(websocket)
