import { severityLabel } from "./format";
import type { Alert } from "./types";

const KEY = "sw-browser-notifications";

export function supported(): boolean {
  return "Notification" in window;
}

export function enabled(): boolean {
  return supported() && Notification.permission === "granted" && localStorage.getItem(KEY) === "on";
}

export async function enable(): Promise<boolean> {
  if ((await Notification.requestPermission()) !== "granted") return false;
  localStorage.setItem(KEY, "on");
  return true;
}

export function disable() {
  localStorage.removeItem(KEY);
}

/** Only for serious alerts, and only while nobody is looking at the page. */
export function notifyBrowser(alert: Alert) {
  if (!enabled() || !document.hidden || !["critical", "high"].includes(alert.severity)) return;
  const note = new Notification(`${severityLabel[alert.severity]}: ${alert.title}`, {
    body: alert.source_ip ?? undefined,
    tag: alert.id,
  });
  note.onclick = () => {
    window.focus();
    window.location.assign(`/alerts/${alert.id}`);
  };
}
