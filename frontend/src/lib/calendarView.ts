/** Pure helpers for the main window's Day, Week, Month and Year views. */

import {
  addDays,
  addMonths,
  addWeeks,
  addYears,
  differenceInCalendarDays,
  differenceInCalendarMonths,
  differenceInCalendarWeeks,
  differenceInCalendarYears,
  getISOWeek,
  getISOWeeksInYear,
  isSameDay,
  isSameMonth,
  isSameYear,
  max,
  min,
  startOfDay,
  startOfMonth,
  startOfWeek,
  startOfYear,
} from "date-fns";
import { type DayTask, hour24, monthGrid, timeText, weekOptions } from "./dates";
import { count, dateOrder, format, language, t } from "./i18n";
import type { CalendarEvent, DateRange, Task } from "./types";

export type ViewMode = "day" | "three" | "workweek" | "week" | "month" | "year" | "agenda";
/** From the closest look to the widest. */
export const VIEW_MODES: ViewMode[] = ["day", "three", "workweek", "week", "month", "year", "agenda"];
/** Always in the top bar; the others are in its last button. */
export const MAIN_MODES = ["day", "week", "month", "year"] as const satisfies ViewMode[];
export const EXTRA_MODES = ["three", "workweek", "agenda"] as const satisfies ViewMode[];
export type ExtraMode = (typeof EXTRA_MODES)[number];
export const VIEW_LABELS: Record<ViewMode, string> = {
  day: "Day",
  three: "3 days",
  workweek: "Work week",
  week: "Week",
  month: "Month",
  year: "Year",
  agenda: "Agenda",
};
/** The key of each view. */
export const VIEW_KEYS: Record<ViewMode, string> = {
  day: "D",
  three: "3",
  workweek: "5",
  week: "W",
  month: "M",
  year: "Y",
  agenda: "A",
};

export function isExtra(mode: ViewMode): mode is ExtraMode {
  return (EXTRA_MODES as readonly ViewMode[]).includes(mode);
}

/** The views with a column for each day. */
export function hasColumns(mode: ViewMode): boolean {
  return mode === "day" || mode === "three" || mode === "workweek" || mode === "week";
}

const THREE = 3;
const WORK_DAYS = 5;

/** The Monday to Friday of the week of `day`. */
function workWeekStart(day: Date): Date {
  const first = startOfWeek(day, weekOptions());
  return addDays(first, (1 - first.getDay() + 7) % 7);
}

/** Where the arrows of the keyboard lead from the shown days: a work week has no weekend to stop on. */
export function followDay(mode: ViewMode, day: Date, shown: DateRange): Date {
  if (mode !== "workweek" || day.getDay() % 6 !== 0) return day;
  const saturday = day.getDay() === 6;
  return day < shown.start ? addDays(day, saturday ? -1 : -2) : addDays(day, saturday ? 2 : 1);
}

const DAY_MIN = 24 * 60;
/** A task with a time is drawn as this many minutes, unless it says how long it takes. */
export const TASK_MINUTES = 30;
/** Shortest block drawn, so a 5-minute event stays readable. */
export const MIN_BLOCK_MINUTES = 25;

/** The days a view shows. Month: the whole 6-week grid. */
export function viewRange(mode: ViewMode, cursor: Date): DateRange {
  const day = startOfDay(cursor);
  switch (mode) {
    case "day":
      return { start: day, end: addDays(day, 1) };
    case "three":
      return { start: day, end: addDays(day, THREE) };
    case "workweek": {
      const start = workWeekStart(day);
      return { start, end: addDays(start, WORK_DAYS) };
    }
    case "agenda": {
      const start = startOfMonth(day);
      return { start, end: addMonths(start, 1) };
    }
    case "week": {
      const start = startOfWeek(day, weekOptions());
      return { start, end: addDays(start, 7) };
    }
    case "month": {
      const grid = monthGrid(day);
      return { start: grid[0], end: addDays(grid[41], 1) };
    }
    case "year": {
      const start = startOfYear(day);
      return { start, end: addYears(start, 1) };
    }
  }
}

/** The cursor after ‹ or › (delta -1 / 1). */
export function stepCursor(mode: ViewMode, cursor: Date, delta: number): Date {
  switch (mode) {
    case "day":
      return addDays(cursor, delta);
    case "three":
      return addDays(cursor, delta * THREE);
    case "workweek":
      return addWeeks(viewRange(mode, cursor).start, delta);
    case "week":
      return addWeeks(cursor, delta);
    case "month":
    case "agenda":
      return addMonths(startOfMonth(cursor), delta);
    case "year":
      return addYears(startOfYear(cursor), delta);
  }
}

/** "Dec 14 – 20", "14 – 20 Dec", "Dec 28 – Jan 3". */
function daySpan(start: Date, last: Date): string {
  if (!isSameMonth(start, last)) return `${format(start, "MMM d")} – ${format(last, "MMM d")}`;
  return language() === "it" || dateOrder() === "dmy"
    ? `${format(start, "d")} – ${format(last, "MMM d")}`
    : `${format(start, "MMM d")} – ${format(last, "d")}`;
}

/** "Tuesday, Dec 15, 2026", "Dec 14 – 20", "December 2026", "2026". */
export function viewTitle(mode: ViewMode, cursor: Date): string {
  switch (mode) {
    case "day":
      return format(cursor, "EEEE, MMM d, yyyy");
    case "month":
    case "agenda":
      return format(cursor, "MMMM yyyy");
    case "year":
      return format(cursor, "yyyy");
    case "three":
    case "workweek":
    case "week": {
      const { start, end } = viewRange(mode, cursor);
      const last = addDays(end, -1);
      if (!isSameYear(start, last)) return `${format(start, "MMM d, yyyy")} – ${format(last, "MMM d, yyyy")}`;
      return daySpan(start, last);
    }
  }
}

/** The toolbar's two-line title: what is shown, where it sits in time, and how far from today. */
export interface ViewHeading {
  /** "Monday, 21", "Dec 21 – 27", "December", "2026". */
  main: string;
  /** "December 2026", "Week 52 · 2026", "2026", "Week 52 of 53". */
  sub: string;
  /** "Today", "4 days ago", "Next week", "This month"... or "" when too far away to help. */
  badge: string;
  /** The view holds today: the badge is highlighted and Today has nowhere to go. */
  current: boolean;
  /** One line for a narrow window: "Mon, Dec 21", "W52 · Dec 21–27", "Dec 2026", "2026". */
  compact: string;
}

function relative(
  n: number,
  unit: "day" | "week" | "month" | "year",
  names: [string, string, string],
  within: number,
): string {
  if (n === 0) return names[1];
  if (n === 1) return names[2];
  if (n === -1) return names[0];
  if (Math.abs(n) > within) return "";
  return n > 0 ? t`In ${count(n, unit)}` : t`${count(-n, unit)} ago`;
}

/** The number of the week that starts on `first`: the ISO week of its Thursday. */
export function weekNumber(first: Date): number {
  return getISOWeek(addDays(first, (4 - first.getDay() + 7) % 7));
}

export function viewHeading(mode: ViewMode, cursor: Date, today: Date): ViewHeading {
  switch (mode) {
    case "day": {
      const n = differenceInCalendarDays(cursor, today);
      return {
        main: format(cursor, "EEEE, d"),
        sub: format(cursor, "MMMM yyyy"),
        badge: relative(n, "day", [t("Yesterday"), t("Today"), t("Tomorrow")], 60),
        current: n === 0,
        compact: format(cursor, isSameYear(cursor, today) ? "EEE, MMM d" : "EEE, MMM d, yyyy"),
      };
    }
    case "three": {
      const { start, end } = viewRange(mode, cursor);
      const last = addDays(end, -1);
      const current = start <= today && today < end;
      const days = daySpan(start, last);
      return {
        main: days,
        sub: format(start, isSameMonth(start, last) ? "MMMM yyyy" : "yyyy"),
        badge: current
          ? t("Today")
          : relative(differenceInCalendarDays(start, today), "day", ["", "", t("Tomorrow")], 60),
        current,
        compact: days.replace(" – ", "–"),
      };
    }
    case "workweek":
    case "week": {
      const { start, end } = viewRange(mode, cursor);
      const last = addDays(end, -1);
      const n = differenceInCalendarWeeks(start, today, weekOptions());
      const days = daySpan(start, last);
      const years = isSameYear(start, last)
        ? format(start, "yyyy")
        : `${format(start, "yyyy")} – ${format(last, "yyyy")}`;
      const week = weekNumber(start);
      return {
        main: days,
        sub: t`Week ${week} · ${years}`,
        badge: relative(n, "week", [t("Last week"), t("This week"), t("Next week")], 52),
        current: n === 0,
        compact: `${t`W${week}`} · ${days.replace(" – ", "–")}`,
      };
    }
    case "month":
    case "agenda": {
      const n = differenceInCalendarMonths(cursor, today);
      return {
        main: format(cursor, "MMMM"),
        sub: format(cursor, "yyyy"),
        badge: relative(n, "month", [t("Last month"), t("This month"), t("Next month")], 12),
        current: n === 0,
        compact: format(cursor, "MMM yyyy"),
      };
    }
    case "year": {
      const n = differenceInCalendarYears(cursor, today);
      const weeks = getISOWeeksInYear(cursor);
      return {
        main: format(cursor, "yyyy"),
        sub: n === 0 ? t`Week ${getISOWeek(today)} of ${weeks}` : count(weeks, "week"),
        badge: relative(n, "year", [t("Last year"), t("This year"), t("Next year")], 1),
        current: n === 0,
        compact: format(cursor, "yyyy"),
      };
    }
  }
}

/** `text` cut into the parts that match a word of `query` and the parts between, for highlighting. */
export function highlightParts(text: string, query: string): { text: string; hit: boolean }[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const lower = text.toLowerCase();
  const marked = new Array<boolean>(text.length).fill(false);
  for (const w of words) {
    for (let i = lower.indexOf(w); i >= 0; i = lower.indexOf(w, i + 1)) marked.fill(true, i, i + w.length);
  }
  const parts: { text: string; hit: boolean }[] = [];
  for (let i = 0; i < text.length; i++) {
    const last = parts.at(-1);
    if (last && last.hit === marked[i]) last.text += text[i];
    else parts.push({ text: text[i], hit: marked[i] });
  }
  return parts;
}

export function unionRange(...ranges: DateRange[]): DateRange {
  return { start: min(ranges.map((r) => r.start)), end: max(ranges.map((r) => r.end)) };
}

export function covers(outer: DateRange | null, inner: DateRange): boolean {
  return outer !== null && outer.start <= inner.start && inner.end <= outer.end;
}

/** Shown in the all-day row: all-day events and anything lasting a whole day or more. */
export function isAllDayLike(event: CalendarEvent): boolean {
  return event.allDay || event.end.getTime() - event.start.getTime() >= DAY_MIN * 60_000;
}

/** Midnight of the last day an event touches (its end is exclusive). */
export function lastTouchedDay(event: CalendarEvent): Date {
  if (event.allDay) return startOfDay(addDays(event.end, -1));
  return startOfDay(new Date(Math.max(event.start.getTime(), event.end.getTime() - 1)));
}

export interface Placed<T> {
  item: T;
  /** Minutes from midnight. */
  top: number;
  height: number;
  /** Side-by-side position among overlapping items. */
  column: number;
  columns: number;
}

interface Span<T> {
  item: T;
  start: number;
  end: number;
}

/**
 * Lay out timed items in a day column: overlapping items share the width, each in the first free column
 * of its group of overlaps.
 */
export function layoutColumns<T>(spans: Span<T>[]): Placed<T>[] {
  const sorted = [...spans].sort((a, b) => a.start - b.start || b.end - a.end);
  const placed: Placed<T>[] = [];
  let group: Placed<T>[] = [];
  let groupEnd = -1;
  let columnEnds: number[] = [];
  const closeGroup = () => {
    for (const p of group) p.columns = columnEnds.length;
    group = [];
    columnEnds = [];
  };
  for (const span of sorted) {
    const end = Math.max(span.end, span.start + MIN_BLOCK_MINUTES);
    if (span.start >= groupEnd) closeGroup();
    let column = columnEnds.findIndex((e) => e <= span.start);
    if (column === -1) column = columnEnds.push(end) - 1;
    else columnEnds[column] = end;
    const p: Placed<T> = { item: span.item, top: span.start, height: end - span.start, column, columns: 1 };
    group.push(p);
    placed.push(p);
    groupEnd = Math.max(groupEnd, end);
  }
  closeGroup();
  return placed;
}

export type GridItem = { kind: "event"; event: CalendarEvent } | { kind: "task"; task: Task };

/** Timed events (clipped to the day) and tasks with a time, placed in `day`'s column. */
export function layoutDay(
  events: readonly CalendarEvent[],
  tasks: readonly Task[],
  day: Date,
): Placed<GridItem>[] {
  const dayStart = startOfDay(day);
  const dayEnd = addDays(dayStart, 1);
  // Clock time, also on the days the clocks change.
  const minutes = (d: Date) =>
    d <= dayStart ? 0 : d >= dayEnd ? DAY_MIN : d.getHours() * 60 + d.getMinutes();
  const spans: Span<GridItem>[] = [];
  for (const event of events) {
    if (isAllDayLike(event) || event.end <= dayStart || event.start >= dayEnd) continue;
    const start = minutes(event.start);
    spans.push({ item: { kind: "event", event }, start, end: Math.max(start, minutes(event.end)) });
  }
  for (const task of tasks) {
    if (!task.dueTime || !isSameDay(task.dueTime, day)) continue;
    const start = minutes(task.dueTime);
    const length = task.durationMinutes || TASK_MINUTES;
    spans.push({ item: { kind: "task", task }, start, end: Math.min(DAY_MIN, start + length) });
  }
  return layoutColumns(spans);
}

export interface Lane<T> {
  item: T;
  /** First column (0-based) and how many columns it spans within the shown days. */
  start: number;
  span: number;
  lane: number;
}

/** All-day bars across `days` (consecutive), stacked in lanes so they never overlap. */
export function allDayLanes(events: readonly CalendarEvent[], days: readonly Date[]): Lane<CalendarEvent>[] {
  if (days.length === 0) return [];
  const first = startOfDay(days[0]);
  const lastEnd = addDays(startOfDay(days[days.length - 1]), 1);
  const bars = events
    .filter((e) => isAllDayLike(e) && e.start < lastEnd && e.end > first)
    .map((item) => {
      const start = Math.max(0, differenceInCalendarDays(item.start, first));
      const end = Math.min(days.length - 1, differenceInCalendarDays(lastTouchedDay(item), first));
      return { item, start, span: Math.max(1, end - start + 1) };
    })
    .sort((a, b) => a.start - b.start || b.span - a.span);
  const laneEnds: number[] = [];
  return bars.map((bar) => {
    let lane = laneEnds.findIndex((e) => e <= bar.start);
    if (lane === -1) lane = laneEnds.push(0) - 1;
    laneEnds[lane] = bar.start + bar.span;
    return { ...bar, lane };
  });
}

/** Tasks due on `day` without a time (shown in the all-day row). */
export function untimedTasks(tasks: readonly Task[], day: Date): Task[] {
  return tasks.filter((t) => !t.dueTime && t.due !== undefined && isSameDay(t.due, day));
}

/** Tasks without a date as the sidebar lists them: each subtask under its parent. Subtasks of a task that
 * has a date are left to that task's details. */
export function undatedTree(
  undated: readonly Task[],
  dated: readonly Task[],
): { task: Task; depth: number }[] {
  const ids = new Set(undated.map((task) => task.id));
  const datedIds = new Set(dated.map((task) => task.id));
  const list: { task: Task; depth: number }[] = [];
  const add = (task: Task, depth: number) => {
    list.push({ task, depth });
    for (const child of undated) if (child.parentId === task.id) add(child, depth + 1);
  };
  for (const task of undated)
    if (!task.parentId || !(ids.has(task.parentId) || datedIds.has(task.parentId))) add(task, 0);
  return list;
}

export interface SearchHit {
  kind: "event" | "task";
  id: string;
  title: string;
  detail: string;
  /** Null: a task without a date. */
  when: Date | null;
  calendarId?: string;
  colorId?: string | null;
}

/** Google descriptions can be HTML: their text only. */
export function plainText(value: string): string {
  if (!/<[a-z][\s\S]*>/i.test(value)) return value;
  const text = value
    .replace(/<br\s*\/?>/gi, "\n")
    .replace(/<\/(p|div|li)>/gi, "\n")
    .replace(/<[^>]*>/g, "");
  const entities: Record<string, string> = { amp: "&", lt: "<", gt: ">", quot: '"', nbsp: " ", "#39": "'" };
  return text
    .replace(/&(amp|lt|gt|quot|nbsp|#39);/g, (_, name: string) => entities[name])
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

/** Events and tasks with every word of `query` in their title, place, notes, guests or labels, soonest first. */
export function search(
  events: readonly CalendarEvent[],
  tasks: readonly Task[],
  query: string,
  limit = 50,
): SearchHit[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return [];
  const matches = (text: string) => {
    const t = text.toLowerCase();
    return words.every((w) => t.includes(w));
  };
  const guests = (e: CalendarEvent) => (e.attendees ?? []).map((a) => `${a.name} ${a.email ?? ""}`).join(" ");
  const hits: SearchHit[] = [
    ...events
      .filter((e) => matches(`${e.title} ${e.location ?? ""} ${plainText(e.description ?? "")} ${guests(e)}`))
      .map((e) => ({
        kind: "event" as const,
        id: e.id,
        title: e.title,
        detail: e.location ?? "",
        when: e.start,
        calendarId: e.calendarId,
        colorId: e.colorId,
      })),
    ...tasks
      .filter((t) => matches(`${t.content} ${t.description ?? ""} ${(t.labels ?? []).join(" ")}`))
      .map((t) => ({
        kind: "task" as const,
        id: t.id,
        title: t.content,
        detail: "Todoist",
        when: t.dueTime ?? t.due ?? null,
      })),
  ];
  const time = (hit: SearchHit) => hit.when?.getTime() ?? Number.POSITIVE_INFINITY;
  return hits.sort((a, b) => time(a) - time(b) || 0).slice(0, limit);
}

export type SearchFilter = "all" | "event" | "task";

export interface SearchGroup {
  /** "TODAY · MON, DEC 21", "TUE, DEC 22", "PAST · WED, DEC 16" (the year added when not today's). */
  label: string;
  today: boolean;
  past: boolean;
  hits: SearchHit[];
}

/**
 * Search results as the toolbar shows them: kept to one kind if `filter` says so, grouped by day,
 * today and what is coming first (soonest first), then tasks without a date, then what is past (most
 * recent first).
 */
export function searchGroups(hits: readonly SearchHit[], filter: SearchFilter, today: Date): SearchGroup[] {
  const ofKind = hits.filter((h) => filter === "all" || h.kind === filter);
  const shown = ofKind.filter((h): h is SearchHit & { when: Date } => h.when !== null);
  const undated = ofKind.filter((h) => h.when === null);
  const start = startOfDay(today).getTime();
  const coming = shown
    .filter((h) => h.when.getTime() >= start)
    .sort((a, b) => a.when.getTime() - b.when.getTime());
  const past = shown
    .filter((h) => h.when.getTime() < start)
    .sort((a, b) => b.when.getTime() - a.when.getTime());
  const groups: SearchGroup[] = [];
  for (const hit of coming) add(hit);
  if (undated.length) groups.push({ label: t("NO DATE"), today: false, past: false, hits: undated });
  for (const hit of past) add(hit);
  return groups;

  function add(hit: SearchHit & { when: Date }): void {
    const day = startOfDay(hit.when);
    const last = groups.at(-1);
    if (last?.hits[0].when && isSameDay(last.hits[0].when, day)) {
      last.hits.push(hit);
      return;
    }
    const isToday = isSameDay(day, today);
    const isPast = day.getTime() < start;
    const date = format(day, isSameYear(day, today) ? "EEE, MMM d" : "EEE, MMM d, yyyy").toUpperCase();
    const firstPast = isPast && !groups.some((g) => g.past);
    groups.push({
      label: isToday ? t`TODAY · ${date}` : firstPast ? t`PAST · ${date}` : date,
      today: isToday,
      past: isPast,
      hits: [hit],
    });
  }
}

export interface AgendaHeading {
  /** "TODAY", "TOMORROW", "YESTERDAY" or the weekday: "THURSDAY". */
  label: string;
  /** "Tue, Dec 15" next to the named days, "Dec 17" otherwise, with the year when it is not today's. */
  sub: string;
}

/** Heading of one day in the sidebar's agenda. */
export function agendaHeading(day: Date, today: Date): AgendaHeading {
  const offset = differenceInCalendarDays(day, today);
  const named = ({ [-1]: t("Yesterday"), 0: t("Today"), 1: t("Tomorrow") } as Record<number, string>)[offset];
  const year = isSameYear(day, today) ? "" : ", yyyy";
  return {
    label: named ?? format(day, "EEEE"),
    sub: format(day, (named ? "EEE, MMM d" : "MMM d") + year),
  };
}

/** One line of the sidebar's agenda: an event or task, with its times in a column of their own. */
export interface AgendaRow {
  item: GridItem;
  from: string;
  to: string;
  /** "Day 2 of 3" of an event that lasts days. */
  part: string;
  past: boolean;
  /** For what is on right now: how long it still lasts. */
  left: string;
  overdue: boolean;
}

/** "40 min", "2 h", "1 h 5 min", rounded up: never "0 min" while it is still on. */
export function lengthText(ms: number): string {
  const minutes = Math.ceil(ms / 60_000);
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return [hours ? `${hours} h` : "", rest ? t`${rest} min` : ""].filter(Boolean).join(" ");
}

/** The agenda of `day`: overdue tasks, then what lasts all day, then the rest by time. */
export function agendaRows(
  items: { events: readonly CalendarEvent[]; tasks: readonly DayTask[] },
  day: Date,
  now: Date,
): AgendaRow[] {
  const dayStart = startOfDay(day);
  const dayEnd = addDays(dayStart, 1);
  const rows: { at: number; row: AgendaRow }[] = [];
  for (const { task, overdue } of items.tasks) {
    const from = overdue ? t("Overdue") : task.dueTime ? timeText(task.dueTime) : t("All day|short");
    const to = overdue && task.due ? format(task.due, "MMM d") : "";
    const at = overdue ? -3 : task.dueTime ? task.dueTime.getTime() : -1;
    const item: GridItem = { kind: "task", task };
    rows.push({ at, row: { item, from, to, part: "", past: false, left: "", overdue } });
  }
  for (const event of items.events) {
    const wholeDay = event.allDay || (event.start <= dayStart && event.end >= dayEnd);
    const days = isAllDayLike(event) ? differenceInCalendarDays(lastTouchedDay(event), event.start) + 1 : 1;
    const started = event.start < dayStart;
    // Past midnight the end still reads well ("8:00 PM, 1:00 AM"); days later it would not.
    const endsHere = days === 1 || event.end <= dayEnd;
    const on = !wholeDay && isSameDay(day, now) && event.start <= now && now < event.end;
    rows.push({
      at: wholeDay ? -2 : Math.max(event.start.getTime(), dayStart.getTime()),
      row: {
        item: { kind: "event", event },
        from: wholeDay ? t("All day|short") : started ? t("Until") : timeText(event.start),
        to: !wholeDay && endsHere ? timeText(event.end) : "",
        part: days > 1 ? t`Day ${differenceInCalendarDays(day, event.start) + 1} of ${days}` : "",
        past: event.end <= now,
        left: on ? lengthText(event.end.getTime() - now.getTime()) : "",
        overdue: false,
      },
    });
  }
  return rows.sort((a, b) => a.at - b.at).map(({ row }) => row);
}

/** Time for a dragged block: "9:00 AM – 10:00 AM". */
export function blockTime(start: Date, end: Date): string {
  return `${timeText(start)} – ${timeText(end)}`;
}

/** Hour labels at the left of the time grid: "12 AM", "1 AM", ... "11 PM", or "00:00" ... "23:00". */
export function hourLabel(hour: number): string {
  return format(new Date(2000, 0, 1, hour), hour24() ? "HH:mm" : "h a");
}
