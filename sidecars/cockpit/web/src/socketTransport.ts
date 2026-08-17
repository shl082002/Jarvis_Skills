export type SocketLike = {
  onopen: ((event: Event) => void) | null;
  onmessage: ((event: MessageEvent) => void) | null;
  onclose: ((event: CloseEvent) => void) | null;
  onerror: ((event: Event) => void) | null;
  close: () => void;
};

export type CockpitSocketOptions<State> = {
  url: string;
  makeSocket: (url: string) => SocketLike;
  pull: () => void;
  accept: (state: State) => void;
  setTimer?: (callback: () => void, delay: number) => number;
  clearTimer?: (timer: number) => void;
  random?: () => number;
  minDelayMs?: number;
  maxDelayMs?: number;
};

export class CockpitSocketTransport<State> {
  private readonly options: Required<
    Pick<
      CockpitSocketOptions<State>,
      "setTimer" | "clearTimer" | "random" | "minDelayMs" | "maxDelayMs"
    >
  > &
    CockpitSocketOptions<State>;
  private socket: SocketLike | null = null;
  private retryTimer: number | null = null;
  private retryAttempt = 0;
  private disposed = false;
  private started = false;

  constructor(options: CockpitSocketOptions<State>) {
    this.options = {
      ...options,
      setTimer: options.setTimer ?? ((callback, delay) => window.setTimeout(callback, delay)),
      clearTimer: options.clearTimer ?? ((timer) => window.clearTimeout(timer)),
      random: options.random ?? Math.random,
      minDelayMs: options.minDelayMs ?? 250,
      maxDelayMs: options.maxDelayMs ?? 8000,
    };
  }

  start(): this {
    if (!this.started && !this.disposed) {
      this.started = true;
      this.connect();
    }
    return this;
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    if (this.retryTimer !== null) {
      this.options.clearTimer(this.retryTimer);
      this.retryTimer = null;
    }
    const socket = this.socket;
    this.socket = null;
    if (socket) {
      socket.onopen = null;
      socket.onmessage = null;
      socket.onclose = null;
      socket.onerror = null;
      socket.close();
    }
  }

  private connect(): void {
    if (this.disposed) return;
    const socket = this.options.makeSocket(this.options.url);
    this.socket = socket;
    socket.onopen = () => {
      if (!this.owns(socket)) return;
      this.retryAttempt = 0;
      this.options.pull();
    };
    socket.onmessage = (event) => {
      if (!this.owns(socket) || typeof event.data !== "string") return;
      try {
        this.options.accept(JSON.parse(event.data) as State);
      } catch {
        // A malformed frame cannot replace the last known-good board state.
      }
    };
    socket.onclose = () => {
      if (!this.owns(socket)) return;
      this.socket = null;
      this.scheduleReconnect();
    };
    socket.onerror = () => {
      if (!this.owns(socket)) return;
      this.scheduleReconnect();
      socket.close();
    };
  }

  private owns(socket: SocketLike): boolean {
    return !this.disposed && this.socket === socket;
  }

  private scheduleReconnect(): void {
    if (this.disposed || this.retryTimer !== null) return;
    const exponential = Math.min(
      this.options.maxDelayMs,
      this.options.minDelayMs * 2 ** this.retryAttempt,
    );
    const jittered = exponential + exponential * 0.25 * this.options.random();
    const delay = Math.min(this.options.maxDelayMs, Math.round(jittered));
    this.retryAttempt += 1;
    this.retryTimer = this.options.setTimer(() => {
      this.retryTimer = null;
      if (!this.disposed) this.connect();
    }, delay);
  }
}
