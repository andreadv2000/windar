import type { GridItem } from "./calendarView";
import type { Box } from "./hoverCard";

/** How long the pointer rests on a card before it opens: crossing the grid opens nothing. */
const REST = 150;

export interface OpenCard {
  item: GridItem;
  /** The part of the card that is on screen. */
  from: Box;
}

/** Text that is not there, not shown, or cut. The slack is for letters taller than their line. */
function isCut(card: HTMLElement, selector: string): boolean {
  const el = card.querySelector<HTMLElement>(selector);
  if (!el?.textContent?.trim() || !el.getClientRects().length) return true;
  if (el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 4) return true;
  const around = (el.parentElement ?? card).getBoundingClientRect();
  return el.getBoundingClientRect().bottom > around.bottom + 2;
}

/** Whether a card leaves out some of what the open one says. */
function hides(card: HTMLElement, item: GridItem, startOnly: boolean): boolean {
  if (card.scrollWidth > card.clientWidth + 1) return true;
  // A bar's own text is its title.
  if (card.querySelector(".title, .bar-text") && isCut(card, ".title, .bar-text")) return true;
  if (item.kind === "task") return item.task.dueTime !== undefined && isCut(card, ".time");
  const { event } = item;
  if (event.location && isCut(card, ".place")) return true;
  return !event.allDay && (startOnly || isCut(card, ".time"));
}

/** The part of `card` that its scroller shows. */
export function visibleBox(card: HTMLElement): Box {
  const box = card.getBoundingClientRect();
  const around = card.closest(".scroller")?.getBoundingClientRect();
  const top = Math.max(box.top, around?.top ?? box.top);
  const bottom = Math.min(box.bottom, around?.bottom ?? box.bottom);
  return { left: box.left, top, width: box.width, height: Math.max(0, bottom - top) };
}

/** The card under the pointer, opened to show all of it. */
export class HoverCards {
  open = $state.raw<OpenCard | null>(null);
  /** The open card went along with a drag: it does not shrink back. */
  taken = false;
  #timer: ReturnType<typeof setTimeout> | undefined;

  /** `startOnly`: the card has only the start of an event, as in the Month view. */
  constructor(private readonly startOnly = false) {}

  /** What a card needs to open under the pointer. */
  on(item: GridItem) {
    return {
      onpointerenter: (e: PointerEvent & { currentTarget: HTMLElement }) => {
        this.close();
        if (e.pointerType === "touch" || e.buttons) return; // scrolling or dragging
        const card = e.currentTarget;
        this.#timer = setTimeout(() => {
          if (!card.isConnected || !hides(card, item, this.startOnly)) return;
          this.taken = false;
          this.open = { item, from: visibleBox(card) };
        }, REST);
      },
      onpointerleave: () => this.close(),
    };
  }

  /** Ends it because its card is dragged; whether it was open. */
  take(): boolean {
    this.taken = this.open !== null;
    this.close();
    return this.taken;
  }

  close = (): void => {
    clearTimeout(this.#timer);
    this.open = null;
  };
}
