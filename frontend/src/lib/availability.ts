/** When people are free: overlaps of a new event, and times for it. */
import { addDays, addMinutes, isSameDay, startOfDay } from "date-fns";
import { timeOn } from "./drag";
import { type EventDraft, localTimeZone } from "./eventDraft";
import { count, format, t } from "./i18n";
import type { CalendarEvent, DateRange } from "./types";
import { fromZone, isZone } from "./zones";

/** The moments a timed draft starts and ends at; null while they make no sense. */
export function draftSpan(draft: EventDraft): DateRange | null {
  if (draft.allDay) return null;
  const at = (date: string, time: string) => {
    const wall = new Date(`${date}T${time}:00`);
    const foreign = draft.timeZone !== localTimeZone() && isZone(draft.timeZone);
    return Number.isNaN(wall.getTime()) || !foreign ? wall : fromZone(wall, draft.timeZone);
  };
  const start = at(draft.startDate, draft.startTime);
  const end = at(draft.endDate, draft.endTime);
  return end > start ? { start, end } : null;
}

/** An event that takes its time: neither all day nor declined. */
function takesTime(event: CalendarEvent): boolean {
  return !event.allDay && event.responseStatus !== "declined" && event.end > event.start;
}

const meet = (a: DateRange, b: DateRange) => a.start < b.end && b.start < a.end;

/** The events at the same time, first come first, without the one being changed. */
export function overlaps(
  span: DateRange | null,
  events: readonly CalendarEvent[],
  except: CalendarEvent | null = null,
): CalendarEvent[] {
  if (!span) return [];
  return events
    .filter((e) => e.id !== except?.id && takesTime(e) && meet(e, span))
    .sort((a, b) => a.start.getTime() - b.start.getTime());
}

/** "At the same time as “Gym” and 2 other events". */
export function overlapText(found: readonly CalendarEvent[]): string {
  if (!found.length) return "";
  const first = found[0].title;
  return found.length === 1
    ? t`At the same time as “${first}”`
    : t`At the same time as “${first}” and ${count(found.length - 1, "event")} more`;
}

/** Minutes after midnight between which times are looked for. */
export const WORK_HOURS = { from: 9 * 60, to: 18 * 60 };
export const WIDE_HOURS = { from: 8 * 60, to: 22 * 60 };
const STEP = 30;

export interface FreeDay {
  day: Date;
  starts: Date[];
}

/**
 * The times when `minutes` in a row are free, one after the other on whole and half hours, on the `days`
 * days from `now` on. `wide`: also in the evening and at the weekend.
 */
export function freeTimes(
  busy: readonly DateRange[],
  minutes: number,
  now: Date,
  days: number,
  wide: boolean,
): FreeDay[] {
  const hours = wide ? WIDE_HOURS : WORK_HOURS;
  const list: FreeDay[] = [];
  for (let i = 0; i < days; i++) {
    const day = addDays(startOfDay(now), i);
    if (!wide && day.getDay() % 6 === 0) continue;
    const starts: Date[] = [];
    for (let at = hours.from; at + minutes <= hours.to; ) {
      const start = timeOn(day, at);
      const span = { start, end: addMinutes(start, minutes) };
      const free = start >= now && !busy.some((b) => meet(b, span));
      if (free) starts.push(start);
      at += free ? Math.max(STEP, Math.ceil(minutes / STEP) * STEP) : STEP;
    }
    if (starts.length) list.push({ day, starts });
  }
  return list;
}

export function busyTimes(
  events: readonly CalendarEvent[],
  except: CalendarEvent | null = null,
): DateRange[] {
  return events.filter((e) => e.id !== except?.id && takesTime(e)).map(({ start, end }) => ({ start, end }));
}

export function freeDayLabel(day: Date, today: Date): string {
  if (isSameDay(day, today)) return t("Today");
  if (isSameDay(day, addDays(today, 1))) return t("Tomorrow");
  return format(day, "EEEE, MMMM d");
}
