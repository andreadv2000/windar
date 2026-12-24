import type { ShapeRect } from "./types";

/** The `[data-shape]` boxes inside `root`, in physical pixels. */
export function shapeRects(root: HTMLElement): ShapeRect[] {
  const dpr = window.devicePixelRatio;
  return Array.from(root.querySelectorAll<HTMLElement>("[data-shape]"), (el) => {
    const box = el.getBoundingClientRect();
    const radius = Number.parseFloat(getComputedStyle(el).borderTopLeftRadius) || 0;
    return { x: box.x * dpr, y: box.y * dpr, w: box.width * dpr, h: box.height * dpr, r: radius * dpr };
  });
}

/**
 * Tell the app where the cards are whenever they move or change size: clicks between and around them
 * go through to whatever is behind the window. Returns a function that stops watching.
 */
export function watchShape(root: HTMLElement, report: (rects: ShapeRect[]) => unknown): () => void {
  let frame = 0;
  let sending = false;
  let changed = false;
  /** One report at a time, the last one always sent: while a card folds they come on every frame, and
   * could overtake each other on their way to the app. */
  const send = async () => {
    changed = true;
    if (sending) return;
    sending = true;
    while (changed) {
      changed = false;
      try {
        await report(shapeRects(root));
      } catch (err) {
        console.warn("shape not sent", err);
      }
    }
    sending = false;
  };
  const schedule = () => {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(send);
  };
  const resize = new ResizeObserver(schedule);
  const observeAll = () => {
    resize.disconnect();
    resize.observe(root);
    for (const el of root.querySelectorAll("[data-shape]")) resize.observe(el);
    schedule();
  };
  const mutations = new MutationObserver(observeAll);
  mutations.observe(root, { childList: true, subtree: true });
  observeAll();
  return () => {
    resize.disconnect();
    mutations.disconnect();
  };
}
