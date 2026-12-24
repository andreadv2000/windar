/** The keyboard in a grid of days: one Tab stop, then the arrows (gridNav.ts). */
import { tick } from "svelte";
import { moveInGrid, type NavDay, type NavPlace, settle } from "./gridNav";

interface Options {
  days: () => NavDay[];
  /** Days in a row. */
  columns: () => number;
  /** Whether a day belongs to the view; the others make it move on. */
  holds: (day: string) => boolean;
  root: () => HTMLElement;
  /** The keys left the view: show `day` and give it the focus. */
  onleave: (day: string) => void;
}

export class GridKeys {
  private wanted = $state.raw<NavPlace>({ day: "", item: null });
  private options: Options;

  constructor(options: Options, start: string) {
    this.options = options;
    this.wanted = { day: start, item: null };
  }

  /** Where Tab enters the grid. */
  private readonly at = $derived.by(() => settle(this.options.days(), this.wanted));

  /** tabindex of a day (`item` null) or of one of its items. */
  tab(day: string, item: string | null = null): 0 | -1 {
    return this.at.day === day && this.at.item === item ? 0 : -1;
  }

  /** The same for an item that lies over several days. */
  tabAcross(item: string): 0 | -1 {
    return this.at.item === item ? 0 : -1;
  }

  async focus(place: NavPlace): Promise<void> {
    this.wanted = place;
    await tick();
    const { day, item } = this.at;
    const selector = item ? `[data-nav="${CSS.escape(item)}"]` : `[data-nav-day="${day}"]`;
    const found = this.options.root().querySelector<HTMLElement>(selector);
    found?.focus({ preventScroll: item === null });
    if (item) found?.scrollIntoView({ block: "nearest" });
  }

  /** The focus came by mouse or Tab: go on from there. */
  onfocusin = (e: FocusEvent): void => {
    const target = e.target as HTMLElement;
    const item = target.closest<HTMLElement>("[data-nav]")?.dataset.nav ?? null;
    const day = target.closest<HTMLElement>("[data-nav-day]")?.dataset.navDay;
    const holds = (d: NavDay) => d.items.some((i) => i.id === item);
    // An item over several days keeps the day the keys came from.
    const here = this.options.days().find((d) => d.key === this.at.day);
    if (item && here && holds(here)) this.wanted = { day: here.key, item };
    else if (day) this.wanted = { day, item };
    else {
      const first = this.options.days().find(holds);
      if (first) this.wanted = { day: first.key, item };
    }
  };

  onkeydown = (e: KeyboardEvent): void => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
    if (!(e.target as HTMLElement).closest("[data-nav], [data-nav-day]")) return;
    const { days, columns, holds, onleave } = this.options;
    const next = moveInGrid(days(), columns(), this.at, e.key);
    if (!next) {
      // At the ends of a day the arrows must not scroll or move the calendar.
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    } else if (holds(next.day)) this.focus(next);
    else onleave(next.day);
    e.preventDefault();
    e.stopPropagation();
  };
}
