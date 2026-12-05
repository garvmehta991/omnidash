/**
 * OmniDash v2 Live Telemetry WebSocket Client.
 * Multiplexed RFC 6455 connection with automatic reconnect and ping benchmarking.
 */

export interface VitalsTelemetryData {
  cpu_percent: number;
  ram_percent: number;
  ram_used_gb: number;
  ram_total_gb: number;
  uptime: string;
  vault_tier: string;
}

class LiveWebSocketClient {
  private socket: WebSocket | null = null;
  private reconnectTimer: number | null = null;
  private channels: Set<string> = new Set(['vitals', 'contests']);
  private listeners: Map<string, Set<(data: any) => void>> = new Map();
  public isConnected = false;
  public lastLatencyMs = 0;

  constructor() {
    this.connect();
  }

  public connect() {
    if (typeof window === 'undefined') return;
    if (this.socket && (this.socket.readyState === WebSocket.OPEN || this.socket.readyState === WebSocket.CONNECTING)) {
      return;
    }

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/live`;

    try {
      this.socket = new WebSocket(wsUrl);

      this.socket.onopen = () => {
        this.isConnected = true;
        this.subscribe([...this.channels]);
        this.emit('connection_change', true);
      };

      this.socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data);
          if (payload.type === 'telemetry') {
            this.emit(payload.channel, payload.data);
          } else if (payload.type === 'pong') {
            const now = performance.now();
            this.lastLatencyMs = Math.round((now - payload.client_ts) * 10) / 10;
            this.emit('latency', this.lastLatencyMs);
          }
        } catch (e) {
          console.debug('WS parse error:', e);
        }
      };

      this.socket.onclose = () => {
        this.isConnected = false;
        this.emit('connection_change', false);
        this.scheduleReconnect();
      };

      this.socket.onerror = () => {
        this.isConnected = false;
      };
    } catch (e) {
      this.scheduleReconnect();
    }
  }

  private scheduleReconnect() {
    if (this.reconnectTimer) return;
    this.reconnectTimer = window.setTimeout(() => {
      this.reconnectTimer = null;
      this.connect();
    }, 2500);
  }

  public subscribe(channels: string[]) {
    channels.forEach(ch => this.channels.add(ch));
    if (this.socket && this.socket.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify({ action: 'subscribe', channels }));
    }
  }

  public sendPing() {
    if (this.socket && this.socket.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify({ action: 'ping', ts: performance.now() }));
    }
  }

  public on(channel: string, callback: (data: any) => void) {
    if (!this.listeners.has(channel)) {
      this.listeners.set(channel, new Set());
    }
    this.listeners.get(channel)!.add(callback);
    return () => this.off(channel, callback);
  }

  public off(channel: string, callback: (data: any) => void) {
    this.listeners.get(channel)?.delete(callback);
  }

  private emit(channel: string, data: any) {
    this.listeners.get(channel)?.forEach(cb => {
      try {
        cb(data);
      } catch (err) {
        console.error('WS subscriber error:', err);
      }
    });
  }
}

export const liveWs = new LiveWebSocketClient();
