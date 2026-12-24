import { addDays, isSameDay, isSameMonth, startOfDay, startOfMonth, startOfWeek } from "date-fns";
import { count, format, t } from "./i18n";
import { prefs, WEEK_START_DAY } from "./prefs.svelte";
import type { CalendarEvent, Task } from "./types";

/** 0 = Sunday. */
function weekStartDay(): 0 | 1 | 6 {
  return WEEK_START_DAY[prefs.weekStart === "system" ? prefs.windows.weekStart : prefs.weekStart];
}

/** The option for date-fns. */
export function weekOptions(): { weekStartsOn: 0 | 1 | 6 } {
  return { weekStartsOn: weekStartDay() };
}

export function hour24(): boolean {
  return prefs.timeFormat === "system" ? prefs.windows.hour24 : prefs.timeFormat === "24h";
}

/** The names of the weekdays from the first one of the week: "EEEEE" = M, "EEE" = Mon. */
export function weekdayLabels(pattern: "EEEEE" | "EEE" = "EEEEE"): string[] {
  const first = startOfWeek(new Date(2000, 0, 1), weekOptions());
  return Array.from({ length: 7 }, (_, i) => format(addDays(first, i), pattern));
}

/** "3:15 PM" or "15:15". */
export function timeText(time: Date): string {
  return format(time, hour24() ? "HH:mm" : "h:mm a");
}

export function dayKey(day: Date): string {
  return format(day, "yyyy-MM-dd");
}

/** Column of a date in the week: 0 = its first day. */
export function weekdayColumn(day: Date): number {
  return (day.getDay() - weekStartDay() + 7) % 7;
}

/** The weeks a month touches, 4 to 6 of them. */
export function monthWeeks(month: Date): Date[][] {
  return chunk(monthGrid(month), 7).filter((week) => week.some((day) => isSameMonth(day, month)));
}

/** The 42 days (6 whole weeks) shown for a month. */
export function monthGrid(month: Date): Date[] {
  const first = startOfWeek(startOfMonth(month), weekOptions());
  return Array.from({ length: 42 }, (_, i) => addDays(first, i));
}

export function chunk<T>(items: readonly T[], size: number): T[][] {
  const out: T[][] = [];
  for (let i = 0; i < items.length; i += size) out.push(items.slice(i, i + size));
  return out;
}

/** Every day from start (inclusive) to end (exclusive). */
export function daysInRange(start: Date, end: Date): Date[] {
  const days: Date[] = [];
  for (let d = startOfDay(start); d < end; d = addDays(d, 1)) days.push(d);
  return days;
}

export function formatTimeRange(start: Date, end: Date): string {
  const sameMeridiem = isSameDay(start, end) && format(start, "a") === format(end, "a");
  return !hour24() && sameMeridiem
    ? `${format(start, "h:mm")} – ${timeText(end)}`
    : `${timeText(start)} – ${timeText(end)}`;
}

/** Time line shown for an event inside the section of `day`. */
export function eventTimeLabel(event: CalendarEvent, day: Date): string {
  if (event.allDay) return t("All day");
  const dayStart = startOfDay(day);
  const dayEnd = addDays(dayStart, 1);
  if (event.start <= dayStart && event.end >= dayEnd) return t("All day");
  if (event.start < dayStart) return t`Until ${timeText(event.end)}`;
  if (event.end > dayEnd) return t`From ${timeText(event.start)}`;
  return formatTimeRange(event.start, event.end);
}

/** A day as read aloud: "Tuesday, December 22, today, 3 items". */
export function dayLabel(day: Date, today: Date, items?: number): string {
  const holds = items === undefined ? "" : items === 0 ? t("nothing planned") : count(items, "item");
  return [format(day, "EEEE, MMMM d"), isSameDay(day, today) ? "today" : "", holds]
    .filter(Boolean)
    .join(", ");
}

/** A task as read aloud: "Buy milk, task, 6:00 PM, done". */
export function taskLabel(task: Task): string {
  const time = task.dueTime ? timeText(task.dueTime) : "";
  return [task.content, "task", time, task.completed ? "done" : ""].filter(Boolean).join(", ");
}

/** Events overlapping `day`, all-day first, then by start time. */
export function eventsOnDay(events: readonly CalendarEvent[], day: Date): CalendarEvent[] {
  const dayStart = startOfDay(day);
  const dayEnd = addDays(dayStart, 1);
  return events
    .filter((e) => e.start < dayEnd && e.end > dayStart)
    .sort((a, b) => Number(b.allDay) - Number(a.allDay) || a.start.getTime() - b.start.getTime());
}

/** Exclamation marks before a task's name, as in the New task form: none for Todoist priority 1. */
export function priorityMark(priority: number): { marks: string; color: string } | null {
  const marks = {
    2: { marks: "!", color: "var(--low)" },
    3: { marks: "!!", color: "var(--medium)" },
    4: { marks: "!!!", color: "var(--high)" },
  };
  return marks[priority as 2 | 3 | 4] ?? null;
}

export interface DayTask {
  task: Task;
  overdue: boolean;
}

/** Tasks due on `day`; open overdue tasks are listed under today. Highest priority first. */
export function tasksOnDay(tasks: readonly Task[], day: Date, today: Date): DayTask[] {
  const isToday = isSameDay(day, today);
  const todayStart = startOfDay(today);
  return tasks
    .filter((t) => t.due && (isSameDay(t.due, day) || (isToday && !t.completed && t.due < todayStart)))
    .map((task) => ({ task, overdue: !task.completed && task.due !== undefined && task.due < todayStart }))
    .sort(
      (a, b) =>
        Number(a.task.completed) - Number(b.task.completed) ||
        Number(b.overdue) - Number(a.overdue) ||
        b.task.priority - a.task.priority ||
        (a.task.dueTime?.getTime() ?? 0) - (b.task.dueTime?.getTime() ?? 0),
    );
}

/**
 * Index of the section visible at scroll offset `y`: the last section whose top is at or above it.
 * `tops` must be sorted ascending.
 */
export function indexAtOffset(tops: readonly number[], y: number): number {
  let lo = 0;
  let hi = tops.length - 1;
  let found = 0;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (tops[mid] <= y) {
      found = mid;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  return found;
}
