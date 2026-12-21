import { refreshSession } from "./api";

export type LiveStatus = "connecting" | "live" | "reconnecting" | "offline";
export type Handler = (data: unknown) => void;
const KINDS = ["alert.created", "alert.updated", "incident.updated", "event.batch", "stats", "reset"] as const;
export type Kind = (typeof KINDS)[number];

const FIRST_DELAY = 1000;
const MAX_DELAY = 20_000;
/** After this many failed attempts we say "disconnected" instead of "reconnecting". */
const GIVE_UP_WORDING = 4;

/**
 * One EventSource for the whole application. The browser resumes short drops by itself and sends
 * Last-Event-ID; after a refused connection we reconnect and pass the position in `since`.
 */
export class LiveStream {
  status: LiveStatus = "connecting";
  private source: EventSource | null = null;
  private timer: ReturnType<typeof setTimeout> | undefined;
  private attempts = 0;
  private position = "";
  private stopped = true;
  private readonly handlers = new Map<Kind, Set<Handler>>();
  private readonly watchers = new Set<() => void>();

  constructor(private readonly onSignedOut: () => void) {}

  start() {
    if (!this.stopped) return;
    this.stopped = false;
    this.open();
  }

  stop() {
    this.stopped = true;
    clearTimeout(this.timer);
    this.source?.close();
    this.source = null;
  }

  on(kind: Kind, handler: Handler): () => void {
    const set = this.handlers.get(kind) ?? new Set();
    this.handlers.set(kind, set.add(handler));
    return () => set.delete(handler);
  }

  watch = (listener: () => void): (() => void) => {
    this.watchers.add(listener);
    return () => this.watchers.delete(listener);
  };

  private setStatus(status: LiveStatus) {
    if (status === this.status) return;
    this.status = status;
    for (const listener of this.watchers) listener();
  }

  private open() {
    const query = this.position ? `?since=${encodeURIComponent(this.position)}` : "";
    const source = new EventSource(`/api/v1/stream${query}`);
    this.source = source;
    source.addEventListener("ready", (e) => {
      this.remember(e);
      this.attempts = 0;
      this.setStatus("live");
    });
    source.addEventListener("signed_out", () => {
      this.stop();
      this.onSignedOut();
    });
    for (const kind of KINDS) {
      source.addEventListener(kind, (e) => {
        this.remember(e);
        this.attempts = 0;
        this.setStatus("live");
        const data: unknown = JSON.parse(e.data as string);
        for (const handler of this.handlers.get(kind) ?? []) handler(data);
      });
    }
    source.onerror = () => {
      this.attempts += 1;
      this.setStatus(this.attempts >= GIVE_UP_WORDING ? "offline" : "reconnecting");
      // CLOSED means the server refused us, so the browser will not try again by itself.
      if (source.readyState === EventSource.CLOSED) this.retry(source);
    };
  }

  private remember(event: MessageEvent) {
    if (event.lastEventId) this.position = event.lastEventId;
  }

  private retry(source: EventSource) {
    source.close();
    clearTimeout(this.timer);
    const delay = Math.min(FIRST_DELAY * 2 ** (this.attempts - 1), MAX_DELAY);
    this.timer = setTimeout(() => {
      void refreshSession().then(() => {
        if (!this.stopped) this.open();
      });
    }, delay);
  }
}
