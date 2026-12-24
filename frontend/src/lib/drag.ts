/** Pure helpers for dragging events and tasks in the Day, Week and Month views. */
import { addDays, addMinutes, differenceInCalendarDays, max, min, startOfDay } from "date-fns";
import type { GridItem } from "./calendarView";

/** Times snap to a quarter of an hour. */
export const SNAP_MINUTES = 15;
const DAY_MINUTES = 24 * 60;
/** A drag starts once the pointer has moved this far; less is a click. */
export const DRAG_PIXELS = 4;

/** A place in the grid: a day, and minutes after midnight or null for the all-day row. */
export interface GridPoint {
  day: Date;
  minutes: number | null;
}

/** Where a dropped item goes. */
export interface Drop {
  start: Date;
  allDay: boolean;
  /** Only when its length changed. */
  end?: Date;
}

/** A task on its way from "No date" to a day of the small calendar; days by their dayKey. */
export interface TaskDrag {
  /** The day under the pointer. */
  over: string | null;
  /** The day of the last drop, where the task's mark lands. */
  landed: string | null;
  dragging: boolean;
}

export function snap(minutes: number): number {
  return Math.min(Math.max(0, Math.round(minutes / SNAP_MINUTES) * SNAP_MINUTES), DAY_MINUTES);
}

/** Wall-clock time on a day, also on the days the clocks change. */
export function timeOn(day: Date, minutes: number): Date {
  return new Date(day.getFullYear(), day.getMonth(), day.getDate(), 0, minutes);
}

export function itemStart(item: GridItem): Date {
  return item.kind === "event" ? item.event.start : (item.task.dueTime ?? item.task.due ?? new Date());
}

export function isUntimed(item: GridItem): boolean {
  return item.kind === "event" ? item.event.allDay : !item.task.dueTime;
}

/** Where `item`, taken at `from`, lands at `to`: into or out of the all-day row, or as far as it was moved. */
export function dropAt(item: GridItem, from: GridPoint, to: GridPoint): Drop {
  const start = itemStart(item);
  const day = addDays(startOfDay(start), differenceInCalendarDays(to.day, from.day));
  if (to.minutes === null) {
    // Events of a day or more with times are in the all-day row too: there they keep their times.
    const minutes = start.getHours() * 60 + start.getMinutes();
    if (from.minutes === null && !isUntimed(item)) return { start: timeOn(day, minutes), allDay: false };
    return { start: day, allDay: true };
  }
  if (from.minutes === null)
    return { start: timeOn(to.day, Math.min(snap(to.minutes), DAY_MINUTES - 30)), allDay: false };
  const old = start.getHours() * 60 + start.getMinutes();
  const by = to.minutes - from.minutes;
  // Moved only sideways: the time stays, also one like 9:10.
  if (Math.abs(by) < SNAP_MINUTES / 2) return { start: timeOn(day, old), allDay: false };
  const minutes = old + by;
  return { start: timeOn(day, Math.min(snap(minutes), DAY_MINUTES - SNAP_MINUTES)), allDay: false };
}

/** An event's start or end dragged to `to`; it keeps at least a quarter of an hour. */
export function resizeTo(start: Date, end: Date, edge: "start" | "end", to: GridPoint): Drop {
  const at = timeOn(to.day, snap(to.minutes ?? 0));
  if (edge === "end") {
    return { start, end: max([at, addMinutes(start, SNAP_MINUTES)]), allDay: false };
  }
  return { start: min([at, addMinutes(end, -SNAP_MINUTES)]), end, allDay: false };
}

/** A span dragged over empty time, in either direction. */
export function spanOf(from: number, to: number): { from: number; to: number } {
  const [a, b] = from <= to ? [from, to] : [to, from];
  const start = Math.floor(a / SNAP_MINUTES) * SNAP_MINUTES;
  return { from: start, to: Math.max(snap(b), start + SNAP_MINUTES) };
}
