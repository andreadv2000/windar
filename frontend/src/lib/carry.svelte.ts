import type { GridItem } from "./calendarView";
import type { Box } from "./hoverCard";
import { type HoverCards, visibleBox } from "./hoverCard.svelte";

/** How long a card takes to rise, and to come down where it is dropped. */
export const LAND = 220;

/** What stays the same during one drag. */
export interface Held {
  /** The card in the grid, and where it was. */
  card: HTMLElement;
  from: Box;
  /** The hover had opened it. */
  open: boolean;
}

/** The card that follows the pointer in a drag. */
export class Carry {
  held = $state.raw<Held | null>(null);
  /** With the times it would get here. */
  item = $state.raw<GridItem | null>(null);
  /** How far it was carried. */
  x = $state(0);
  y = $state(0);
  /** Dropped: where it comes down. */
  landing = $state.raw<Box | null>(null);
  #pressed: { card: HTMLElement; x: number; y: number } | null = null;
  #timer: ReturnType<typeof setTimeout> | undefined;
  #frame = 0;

  constructor(private readonly hover: HoverCards) {}

  /** A press on a card, which may become a drag. */
  press(e: PointerEvent): void {
    this.#pressed = { card: e.currentTarget as HTMLElement, x: e.clientX, y: e.clientY };
  }

  move(e: PointerEvent, item: GridItem): void {
    if (!this.#pressed) return;
    const { card, x, y } = this.#pressed;
    if (!this.held || this.landing) {
      this.#stop();
      this.landing = null;
      this.held = { card, from: visibleBox(card), open: this.hover.take() };
    }
    this.item = item;
    this.x = e.clientX - x;
    this.y = e.clientY - y;
  }

  /** Comes down at `box`, or where it was taken from. */
  drop(box?: Box | null): void {
    this.#pressed = null;
    if (!this.held || this.landing) return;
    const { card, from } = this.held;
    this.landing = box ?? (card.isConnected ? visibleBox(card) : from);
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (still) {
      this.end();
      return;
    }
    // From the next frame on: the views first show the change, which can take longer than this.
    this.#frame = requestAnimationFrame(() => {
      this.#timer = setTimeout(this.end, LAND);
    });
  }

  #stop(): void {
    cancelAnimationFrame(this.#frame);
    clearTimeout(this.#timer);
  }

  end = (): void => {
    this.#stop();
    this.held = null;
    this.landing = null;
  };
}
