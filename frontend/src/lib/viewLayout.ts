/** Pure helpers for how the Day, Week, Month and Year views lay out what they show. */
import { addDays, isSameDay, max, startOfDay } from "date-fns";
import { allDayLanes, type GridItem, type Lane, type Placed } from "./calendarView";
import { dayKey, hour24, timeText } from "./dates";
import { format } from "./i18n";
import { coveredHours } from "./miniMonth";
import type { CalendarEvent, Task } from "./types";

const DAY_MINUTES = 24 * 60;

/** How much wider the chosen day of a week is than the others. */
const WIDE = 1.9;

export interface Share {
  /** Where a column starts and how wide it is, as parts of all of them together (0 to 1). */
  left: number;
  width: number;
}

/** The columns of a week, one of them wider (`wide` -1: none). */
export function columnShares(count: number, wide: number): Share[] {
  const weight = (i: number) => (i === wide ? WIDE : 1);
  const total = Array.from({ length: count }, (_, i) => weight(i)).reduce((a, b) => a + b, 0);
  let left = 0;
  return Array.from({ length: count }, (_, i) => {
    const share = { left, width: weight(i) / total };
    left += share.width;
    return share;
  });
}

/** The column at `x` (0 to 1); outside them, the nearest. */
export function columnAt(shares: readonly Share[], x: number): number {
  const found = shares.findIndex((s) => x < s.left + s.width);
  return found === -1 ? shares.length - 1 : found;
}

/** Height of the thin row that stands for the hours of the night, in pixels. */
export const NIGHT_HEIGHT = 26;
/** An hour is never lower than this: below it the hours scroll. */
const LEAST_HOUR = 40;
/** The hours that are always shown. */
const MORNING = 8 * 60;
const EVENING = 20 * 60;

export interface HourWindow {
  /** Minutes after midnight, whole hours. */
  from: number;
  to: number;
}

/**
 * The hours worth showing: from 8 to 20, and as much more as the days need. An event that goes on past
 * midnight does not open the whole night: it runs through its thin row.
 */
export function hourWindow(days: readonly { day: Date; placed: readonly Placed<GridItem>[] }[]): HourWindow {
  let from = MORNING;
  let to = EVENING;
  for (const { day, placed } of days) {
    for (const p of placed) {
      const began = p.item.kind === "event" && p.item.event.start < startOfDay(day);
      const goesOn = p.item.kind === "event" && p.item.event.end > addDays(startOfDay(day), 1);
      if (!began) from = Math.min(from, Math.floor(p.top / 60) * 60);
      const end = goesOn ? Math.floor(p.top / 60) * 60 + 120 : Math.ceil((p.top + p.height) / 60) * 60;
      if (!(began && goesOn)) to = Math.max(to, end);
    }
  }
  // One hour is not worth folding.
  return { from: from <= 60 ? 0 : from, to: to >= DAY_MINUTES - 60 ? DAY_MINUTES : to };
}

export interface HourScale {
  /** Pixels per minute between `from` and `to`. */
  px: number;
  height: number;
  /** Where a minute is, in pixels; the folded hours are squeezed into their rows. */
  y: (minutes: number) => number;
  /** The minute at a height; the folded hours are not to be pointed at. */
  minutes: (y: number) => number;
}

/** The hours of `shown` over `room` pixels; the rest of the day folded into thin rows. */
export function hourScale({ from, to }: HourWindow, room: number): HourScale {
  const above = from > 0 ? NIGHT_HEIGHT : 0;
  const below = to < DAY_MINUTES ? NIGHT_HEIGHT : 0;
  const px = Math.max(LEAST_HOUR / 60, (room - above - below) / (to - from));
  const end = above + (to - from) * px;
  return {
    px,
    height: end + below,
    y: (m) => {
      if (m < from) return (m / from) * above;
      if (m > to) return end + ((m - to) / (DAY_MINUTES - to)) * below;
      return above + (m - from) * px;
    },
    minutes: (y) => Math.min(to, Math.max(from, from + (y - above) / px)),
  };
}

/** Free time of an hour or more between `from` and `to`, in minutes after midnight. */
export function freeGaps(placed: readonly Placed<GridItem>[], { from, to }: HourWindow): HourWindow[] {
  const gaps: HourWindow[] = [];
  let at = from;
  const add = (until: number) => {
    if (until - at >= 60) gaps.push({ from: at, to: until });
  };
  for (const p of placed.toSorted((a, b) => a.top - b.top)) {
    if (p.item.kind === "event" && p.item.event.responseStatus === "declined") continue;
    add(Math.min(p.top, to));
    at = Math.max(at, p.top + p.height);
  }
  add(to);
  return gaps;
}

/**
 * The times of a block, as short as they can be: "9 – 11 AM", "9:30 AM – 1 PM", "09:00 – 11:00". `bare`:
 * "9:30 – 1", where there is little room and the hours are at the side.
 */
export function spanTime(start: Date, end: Date, bare = false): string {
  if (hour24()) return `${timeText(start)} – ${timeText(end)}`;
  const half = bare || (format(start, "a") === format(end, "a") && isSameDay(start, end)) ? "" : " a";
  const pattern = (d: Date) => (d.getMinutes() ? "h:mm" : "h");
  return `${format(start, pattern(start) + half)} – ${format(end, bare ? pattern(end) : `${pattern(end)} a`)}`;
}

/** "9 AM", "1:30 PM", "13:30". */
export function shortTime(time: Date): string {
  return hour24() ? timeText(time) : format(time, time.getMinutes() ? "h:mm a" : "h a");
}

export interface MonthDay {
  /** Rows taken by the bars over this day: what comes below them starts there. */
  taken: number;
  items: GridItem[];
  /** How many things there was no room for. */
  more: number;
}

/**
 * A week of the Month view: what lasts days in one bar across them, the rest in each day below. `rows`:
 * how many lines fit in a day. The last one is kept free of bars, for "+3 more".
 */
export function monthWeek(
  week: readonly Date[],
  events: readonly CalendarEvent[],
  rows: number,
  itemsOf: (day: Date) => GridItem[],
): { bars: Lane<CalendarEvent>[]; days: MonthDay[] } {
  const lanes = allDayLanes(events, week);
  const bars = lanes.filter((l) => l.lane < rows - 1);
  const days = week.map((day, i) => {
    const over = lanes.filter((l) => l.start <= i && i < l.start + l.span);
    const shown = over.filter((l) => l.lane < rows - 1);
    const hidden = over.length - shown.length;
    const taken = Math.max(0, ...shown.map((l) => l.lane + 1));
    const items = itemsOf(day);
    const fits = hidden === 0 && taken + items.length <= rows;
    const room = fits ? items.length : Math.max(0, rows - 1 - taken);
    return { taken, items: items.slice(0, room), more: hidden + Math.max(0, items.length - room) };
  });
  return { bars, days };
}

export interface YearDay {
  /** Hours planned; events at the same time count once. */
  hours: number;
  /** Events and open tasks, also those without a time. */
  items: number;
}

/** What each day (yyyy-MM-dd) of a year holds; free days are left out. `calendarId` null: everything. */
export function yearLoad(
  events: readonly CalendarEvent[],
  tasks: readonly Task[],
  range: { start: Date; end: Date },
  calendarId: string | null,
): Map<string, YearDay> {
  const byDay = new Map<string, { day: Date; events: CalendarEvent[]; tasks: number }>();
  const at = (day: Date) => {
    const key = dayKey(day);
    const entry = byDay.get(key) ?? { day, events: [], tasks: 0 };
    byDay.set(key, entry);
    return entry;
  };
  for (const e of events) {
    if (e.responseStatus === "declined" || (calendarId !== null && e.calendarId !== calendarId)) continue;
    const last = Math.min(+e.end, +range.end);
    let day = startOfDay(max([range.start, e.start]));
    for (; +day < last; day = addDays(day, 1)) at(day).events.push(e);
  }
  if (calendarId === null)
    for (const task of tasks)
      if (task.due && !task.completed && task.due >= range.start && task.due < range.end)
        at(startOfDay(task.due)).tasks++;
  return new Map(
    [...byDay].map(([key, { day, events: held, tasks: due }]) => [
      key,
      {
        hours: coveredHours(
          held.filter((e) => !e.allDay && +e.end - +e.start < DAY_MINUTES * 60_000),
          day,
          addDays(day, 1),
        ),
        items: held.length + due,
      },
    ]),
  );
}

/** How strong a day's color is in the Year view, in percent. */
export function yearShade(day: YearDay | undefined): number {
  if (!day) return 0;
  return Math.round(Math.min(56, 14 + day.hours * 6));
}
