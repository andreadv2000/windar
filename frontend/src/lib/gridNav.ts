/** Moving through the days of a view and what they hold with the keyboard. */
import { addDays, format, parse } from "date-fns";

/** An item of a day, in the order the keys go through them. */
export interface NavItem {
  /** The element's `data-nav`. */
  id: string;
  /** Minutes after midnight; -1 = no time. */
  top: number;
}

export interface NavDay {
  /** yyyy-MM-dd */
  key: string;
  items: NavItem[];
}

export interface NavPlace {
  day: string;
  /** Null: the day itself. */
  item: string | null;
}

const shifted = (key: string, days: number) =>
  format(addDays(parse(key, "yyyy-MM-dd", new Date()), days), "yyyy-MM-dd");

/** Where an item or day is, or the nearest thing still there. */
export function settle(days: readonly NavDay[], at: NavPlace): NavPlace {
  const day = days.find((d) => d.key === at.day);
  if (!day) return { day: days[0]?.key ?? at.day, item: null };
  return day.items.some((i) => i.id === at.item) ? at : { day: at.day, item: null };
}

/**
 * Where `key` leads from `at`; null when it does not move. The day may lie outside `days`: then the view
 * has to follow. `columns`: days in a row; several rows make a month.
 *
 * Left and Right change the day, keeping to the time of day. Down goes through the day's items, and from
 * the last one to the next row; Up goes back.
 */
export function moveInGrid(
  days: readonly NavDay[],
  columns: number,
  at: NavPlace,
  key: string,
): NavPlace | null {
  const index = days.findIndex((d) => d.key === at.day);
  if (index < 0) return null;
  const { items } = days[index];
  const place = items.findIndex((i) => i.id === at.item);
  const rows = days.length > columns;
  const row = index - (index % columns);
  switch (key) {
    case "ArrowLeft":
    case "ArrowRight": {
      const step = key === "ArrowLeft" ? -1 : 1;
      const next = days[index + step];
      const top = items[place]?.top;
      // From a day, to the day; from an item, to the one nearest in time.
      const near =
        top === undefined || !next?.items.length
          ? null
          : next.items.reduce((a, b) => (Math.abs(b.top - top) < Math.abs(a.top - top) ? b : a)).id;
      return { day: shifted(at.day, step), item: near };
    }
    case "ArrowDown":
      if (place < items.length - 1) return { day: at.day, item: items[place + 1].id };
      return rows ? { day: shifted(at.day, columns), item: null } : null;
    case "ArrowUp":
      if (place > 0) return { day: at.day, item: items[place - 1].id };
      if (place === 0) return { day: at.day, item: null };
      return rows ? { day: shifted(at.day, -columns), item: null } : null;
    case "Home":
      return { day: days[row].key, item: null };
    case "End":
      return { day: days[Math.min(row + columns, days.length) - 1].key, item: null };
    default:
      return null;
  }
}
