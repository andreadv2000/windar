/**
 * The Maximize button is drawn here, but the mouse on it goes to Windows, which shows its Snap layouts
 * there (desktop/frame.py). So Windows is told where the button is, and tells what the mouse does on it.
 */
import type { DataSource } from "./types";

type ButtonState = "" | "hover" | "press";

let place: DataSource["placeMaximizeButton"];

export const nativeButton = $state<{ state: ButtonState; follow: (button: HTMLElement) => () => void }>({
  state: "",
  follow(button) {
    let sent = "";
    const send = () => {
      const { left, top, right, bottom } = button.getBoundingClientRect();
      const now = [left, top, right, bottom].join();
      if (now === sent || right <= left) return;
      sent = now;
      place?.(left, top, right, bottom).catch((err: unknown) => console.warn("button not placed", err));
    };
    // It only moves with the window's width: a page's bar always ends with it.
    const observer = new ResizeObserver(send);
    observer.observe(document.documentElement);
    return () => observer.disconnect();
  },
});

export function listenToFrame(source: DataSource): void {
  place = source.placeMaximizeButton?.bind(source);
  window.__windarMaximizeButton = (state) => (nativeButton.state = state);
}
