export class RealtimeClient {
  constructor(onEvent) {
    this.onEvent = onEvent;
    this.ws = null;
    this.reconnectTimer = null;
    this.pingTimer = null;
    this.attempt = 0;
  }

  connect() {
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return;
    }
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const token = localStorage.getItem('pulsewa_token') || '';
    const qs = token ? `?token=${encodeURIComponent(token)}` : '';
    const url = `${proto}//${window.location.host}/ws${qs}`;

    this.ws = new WebSocket(url);
    this.ws.onopen = () => {
      this.attempt = 0;
      this.startPing();
    };

    this.ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        if (msg.event && msg.event !== 'pong') {
          this.onEvent(msg.event, msg.data);
        }
      } catch (err) {
        console.error('WS parse error:', err);
      }
    };

    this.ws.onclose = () => {
      this.stopPing();
      this.scheduleReconnect();
    };

    this.ws.onerror = () => {
      this.ws?.close();
    };
  }

  startPing() {
    this.stopPing();
    this.pingTimer = setInterval(() => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send('ping');
      }
    }, 25000);
  }

  stopPing() {
    if (this.pingTimer) {
      clearInterval(this.pingTimer);
      this.pingTimer = null;
    }
  }

  scheduleReconnect() {
    if (this.reconnectTimer) return;
    this.attempt += 1;
    const delay = Math.min(15000, 1000 * Math.pow(2, Math.min(this.attempt, 4)));
    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;
      this.connect();
    }, delay);
  }
}
