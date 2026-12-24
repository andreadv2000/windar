/** What the sidebar's small calendar says about days, weeks and months: how full they are. */

import { addDays, startOfDay, startOfMonth } from "date-fns";
import { isAllDayLike } from "./calendarView";
import type { DayTask } from "./dates";
import type { Colored } from "./eventColors";
import { count, language, t } from "./i18n";
import type { CalendarEvent } from "./types";

const HOUR_MS = 3_600_000;
/** The bar under a day: its width with nothing but a moment on it, for each hour, and at most. */
const BAR_LEAST = 4;
const BAR_PER_HOUR = 4;
const BAR_MOST = 28;
/** The bar under a month of the picker, in pixels. */
const MONTH_BAR = { least: 6, perHour: 0.5, most: 64 };

export interface DayLoad {
  /** Hours with something planned; events at the same time count once. */
  hours: number;
  /** The hours of each calendar, in order of time: the colored parts of the bar. */
  parts: { color: string; hours: number }[];
  /** Color of the first event that takes the whole day, or several: a trip is not 24 hours of work. */
  allDay: string | null;
  /** Open tasks due, on today also the overdue ones. */
  due: number;
  /** Nothing at all. */
  free: boolean;
}

const attends = (e: CalendarEvent) => e.responseStatus !== "declined";

/** Hours covered by the events between two moments, overlaps counted once. */
export function coveredHours(events: readonly CalendarEvent[], from: Date, to: Date): number {
  const spans = events
    .map((e) => [Math.max(+e.start, +from), Math.min(+e.end, +to)])
    .filter(([start, end]) => end > start)
    .sort((a, b) => a[0] - b[0]);
  let total = 0;
  let reached = Number.NEGATIVE_INFINITY;
  for (const [start, end] of spans) {
    total += Math.max(0, end - Math.max(start, reached));
    reached = Math.max(reached, end);
  }
  return total / HOUR_MS;
}

export function dayLoad(
  items: { events: readonly CalendarEvent[]; tasks: readonly DayTask[] },
  day: Date,
  color: (event: Colored) => string,
): DayLoad {
  const from = startOfDay(day);
  const to = addDays(from, 1);
  const events = items.events.filter(attends);
  const timed = events.filter((e) => !isAllDayLike(e));
  const parts = new Map<string, number>();
  for (const e of timed) {
    const c = color(e);
    parts.set(c, (parts.get(c) ?? 0) + coveredHours([e], from, to));
  }
  const whole = events.find(isAllDayLike);
  const due = items.tasks.filter((t) => !t.task.completed).length;
  return {
    hours: coveredHours(timed, from, to),
    parts: [...parts].map(([c, hours]) => ({ color: c, hours })),
    allDay: whole ? color(whole) : null,
    due,
    free: events.length === 0 && due === 0,
  };
}

export function barWidth(hours: number): number {
  return Math.round(Math.min(BAR_MOST, BAR_LEAST + hours * BAR_PER_HOUR));
}

/** "2.5 h", "40 min". */
export function hoursText(hours: number): string {
  if (hours < 1) return t`${Math.round(hours * 60)} min`;
  const text = String(Math.round(hours * 10) / 10);
  return `${language() === "it" ? text.replace(".", ",") : text} h`;
}

/** "13 h · 1 task · 2 days free", without what is zero. */
export function weekText(days: readonly DayLoad[]): string {
  const hours = days.reduce((sum, d) => sum + d.hours, 0);
  const due = days.reduce((sum, d) => sum + d.due, 0);
  const free = days.filter((d) => d.free).length;
  const texts = [
    hours > 0 && hoursText(hours),
    due > 0 && count(due, "task"),
    free > 0 && t`${count(free, "day")} free`,
  ];
  return texts.filter(Boolean).join(" · ");
}

/** The bars of a year's months, in pixels; 0 for a month without timed events. */
export function monthBars(events: readonly CalendarEvent[], year: number): number[] {
  const timed = events.filter((e) => !isAllDayLike(e) && attends(e));
  return Array.from({ length: 12 }, (_, i) => {
    const from = startOfMonth(new Date(year, i, 1));
    const to = new Date(year, i + 1, 1);
    const hours = coveredHours(
      timed.filter((e) => e.start < to && e.end > from),
      from,
      to,
    );
    return hours ? Math.round(Math.min(MONTH_BAR.most, MONTH_BAR.least + hours * MONTH_BAR.perHour)) : 0;
  });
}
