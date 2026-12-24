/** Keeps a WebSocket to SkyDeck open and passes its messages on. */

const RETRY_MS = [500, 1000, 2000, 4000];
const SILENCE_MS = 5000;

export class Connection {
  /**
   * @param {(message: {type: string, data: object}) => void} onMessage
   * @param {() => void} onClose
   */
  constructor(onMessage, onClose) {
    this.onMessage = onMessage;
    this.onClose = onClose;
    this.attempt = 0;
    this.expectData = false;
    this.open();
    setInterval(() => this.checkSilence(), 1000);
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && !this.socket) this.open();
    });
  }

  open() {
    clearTimeout(this.timer);
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    const socket = new WebSocket(`${scheme}://${location.host}/ws`);
    this.socket = socket;
    this.lastMessage = Date.now();
    socket.onmessage = (event) => {
      if (socket !== this.socket) return;
      this.lastMessage = Date.now();
      this.attempt = 0;
      const message = JSON.parse(event.data);
      if (message.type === "status") this.expectData = ["live", "paused"].includes(message.data.status);
      this.onMessage(message);
    };
    socket.onclose = () => {
      if (socket === this.socket) this.lost();
    };
  }

  /** A phone that slept can hold a dead socket that never reports closing. */
  checkSilence() {
    if (!this.socket) return;
    const connecting = this.socket.readyState === WebSocket.CONNECTING;
    if ((this.expectData || connecting) && Date.now() - this.lastMessage > SILENCE_MS) {
      const dead = this.socket;
      this.lost();
      dead.close();
    }
  }

  lost() {
    this.socket = null;
    this.expectData = false;
    this.onClose();
    const delay = RETRY_MS[Math.min(this.attempt++, RETRY_MS.length - 1)];
    this.timer = setTimeout(() => this.open(), delay);
  }
}
