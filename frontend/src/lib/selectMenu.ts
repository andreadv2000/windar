/** Where a drop-down list goes, and what typing in it finds. */

/** Between the button and its list, and between the list and the window's edge. */
const GAP = 6;
const MARGIN = 10;
/** The list goes above only when less than this fits below, in pixels. */
const LEAST_BELOW = 160;

interface Box {
  top: number;
  bottom: number;
  right: number;
}

export interface MenuPlace {
  left: number;
  top: number;
  maxHeight: number;
  /** Above the button. */
  above: boolean;
}

/** Under the button, right edges aligned; above it when there is no room below and more above. */
export function placeMenu(
  button: Box,
  menu: { width: number; height: number },
  view: { width: number; height: number },
): MenuPlace {
  const below = view.height - button.bottom - GAP - MARGIN;
  const over = button.top - GAP - MARGIN;
  const above = below < Math.min(menu.height, LEAST_BELOW) || (below < menu.height && over >= menu.height);
  const up = above && over > below;
  const maxHeight = Math.max(0, up ? over : below);
  return {
    left: Math.max(MARGIN, Math.min(button.right - menu.width, view.width - menu.width - MARGIN)),
    top: up ? button.top - GAP - Math.min(menu.height, maxHeight) : button.bottom + GAP,
    maxHeight,
    above: up,
  };
}

/** The option that starts with what was typed; typing one letter again goes to the next one with it. */
export function findTyped(labels: readonly string[], typed: string, at: number): number {
  const text = typed.toLowerCase();
  const again = text.length > 1 && [...text].every((c) => c === text[0]);
  const start = text.length === 1 || again ? at + 1 : at;
  const search = again ? text[0] : text;
  for (let i = 0; i < labels.length; i++) {
    const index = (Math.max(start, 0) + i) % labels.length;
    if (labels[index].toLowerCase().startsWith(search)) return index;
  }
  return -1;
}
