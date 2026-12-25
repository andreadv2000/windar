import {
  addDays,
  addMinutes,
  differenceInCalendarDays,
  differenceInMinutes,
  isSameDay,
  isValid,
  parse,
  startOfDay,
} from "date-fns";
import { isRepository } from "./github";
import { count, format, formatInside, language, type Noun, t } from "./i18n";
import type {
  Alert,
  CalendarEvent,
  NewEventInput,
  NewTaskInput,
  PickedFile,
  Priority,
  Repeat,
  Task,
  Weekday,
} from "./types";

/** Form state of the "New event" sheet. Dates and times as the native inputs give them. */
export interface EventDraft {
  title: string;
  location: string;
  allDay: boolean;
  /** yyyy-MM-dd */
  startDate: string;
  /** HH:mm (24 h) */
  startTime: string;
  /** yyyy-MM-dd; for all-day events the last day (inclusive). */
  endDate: string;
  /** HH:mm (24 h) */
  endTime: string;
  timeZone: string;
  calendarId: string;
  /** Null = does not repeat; undefined = as its series does. */
  recurrence: Repeat | null | undefined;
  /** Email addresses. */
  guests: string[];
  meet: boolean;
  alert: Alert;
  /** One of EVENT_COLORS; "" = its calendar's. */
  colorId: string;
  notes: string;
  attachments: PickedFile[];
}

/** Form state of the "New task" sheet. */
export interface TaskDraft {
  title: string;
  /** yyyy-MM-dd; "" = no date */
  date: string;
  /** HH:mm; "" = no time */
  time: string;
  /** How many minutes it takes; null = not said. */
  minutes: number | null;
  /** In Todoist's words ("every day"); "" = does not repeat */
  repeat: string;
  labels: string[];
  priority: Priority;
  /** null = Inbox */
  projectId: string | null;
  notes: string;
}

/** What the item sheet edits instead of making something new. */
export type Editing = { kind: "event"; event: CalendarEvent } | { kind: "task"; task: Task };

export type Result<T> = { ok: true; value: T } | { ok: false; error: string };

const DATE = "yyyy-MM-dd";
const TIME = "HH:mm";
const DEFAULT_START_MIN = 9 * 60;
const LAST_START_MIN = 23 * 60;
const DEFAULT_DURATION_MIN = 60;

/** The choices of the Alert row, in order. */
export const ALERTS: Alert[] = ["default", "none", 0, 5, 10, 15, 30, 60, 120, 1440, 2880, 10080];

export function alertLabel(alert: Alert): string {
  if (alert === "default") return t("Calendar default");
  if (alert === "none") return t("None");
  if (alert === 0) return t("At time of event");
  const [n, unit]: [number, Noun] =
    alert % 10080 === 0
      ? [alert / 10080, "week"]
      : alert % 1440 === 0
        ? [alert / 1440, "day"]
        : alert % 60 === 0
          ? [alert / 60, "hour"]
          : [alert, "minute"];
  return t`${count(n, unit)} before`;
}

/** The choices for how long a task takes. */
const TASK_LENGTHS = [15, 30, 45, 60, 90, 120, 180, 240];

/** Those, and the one it has. */
export function taskLengths(now: number | null): (number | null)[] {
  const all = now && !TASK_LENGTHS.includes(now) ? [...TASK_LENGTHS, now] : [...TASK_LENGTHS];
  return [null, ...all.sort((a, b) => a - b)];
}

/** "1 hour 30 minutes". */
export function lengthLabel(minutes: number | null): string {
  if (!minutes) return t("Not set");
  const [hours, rest] = [Math.floor(minutes / 60), minutes % 60];
  return [hours && count(hours, "hour"), rest && count(rest, "minute")].filter(Boolean).join(" ");
}

export const WEEKDAYS: Weekday[] = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"];
/** Any day that falls on `weekday`, to write its name. */
export function sampleDay(weekday: Weekday): Date {
  return new Date(2024, 0, 1 + WEEKDAYS.indexOf(weekday));
}

const UNITS = { daily: "day", weekly: "week", monthly: "month", yearly: "year" } as const;
const ORDINALS = ["first", "second", "third", "fourth", "last"];

export function weekdayOf(day: Date): Weekday {
  return WEEKDAYS[(day.getDay() + 6) % 7];
}

/** A repetition with nothing but its frequency. */
export function every(freq: Repeat["freq"]): Repeat {
  return { freq, interval: 1, days: [], onWeekday: false, until: null, count: null };
}

/** "On the second Tuesday"; the fifth one counts as the last. */
export function onNthWeekday(day: Date): string {
  const nth = Math.floor((day.getDate() - 1) / 7);
  const name = formatInside(day, "EEEE");
  if (language() !== "it") return `On the ${ORDINALS[nth]} ${name}`;
  if (day.getDay() === 0)
    return `${["La prima", "La seconda", "La terza", "La quarta", "L’ultima"][nth]} ${name}`;
  return `${["Il primo", "Il secondo", "Il terzo", "Il quarto", "L’ultimo"][nth]} ${name}`;
}

/** "Every 2 weeks on Mon, Thu, until Jan 5, 2027". `start`: yyyy-MM-dd of the first occurrence. */
export function repeatLabel(repeat: Repeat | null, start: string): string {
  if (!repeat) return t("Never");
  const unit = UNITS[repeat.freq];
  let text = repeat.interval === 1 ? t(`Every ${unit}`) : t`Every ${count(repeat.interval, unit)}`;
  if (repeat.freq === "weekly" && repeat.days.length)
    text += t` on ${WEEKDAYS.filter((d) => repeat.days.includes(d))
      .map((d) => formatInside(sampleDay(d), "EEE"))
      .join(", ")}`;
  const first = parse(start, DATE, new Date());
  if (repeat.freq === "monthly" && repeat.onWeekday && isValid(first)) {
    const day = onNthWeekday(first);
    text += `${language() === "it" ? ", " : " "}${day.charAt(0).toLowerCase()}${day.slice(1)}`;
  }
  if (repeat.until) text += t`, until ${format(parse(repeat.until, DATE, new Date()), "MMM d, yyyy")}`;
  if (repeat.count) text += `, ${count(repeat.count, "time")}`;
  return text;
}

/** An email address, as strict as Python's check (EMAIL in models.py). */
export function isEmail(text: string): boolean {
  return /^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$/.test(text);
}

/** The zone of this computer, e.g. "Europe/Vienna". */
export function localTimeZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone;
}

/** "Europe/Vienna" -> "Vienna", "America/Argentina/Buenos_Aires" -> "Buenos Aires". */
export function zoneLabel(zone: string): string {
  return (zone.split("/").at(-1) ?? zone).replaceAll("_", " ");
}

function hhmm(totalMinutes: number): string {
  return format(addMinutes(new Date(2000, 0, 1), totalMinutes), TIME);
}

/**
 * Today: the next full hour. Other days: 9:00. `atMinutes` (a click in the time grid) wins.
 * One hour long, or until `untilMinutes`; never past midnight.
 */
export function defaultDraft(
  day: Date,
  now: Date,
  calendarId: string,
  timeZone: string,
  atMinutes?: number,
  untilMinutes?: number,
): EventDraft {
  const start =
    atMinutes !== undefined
      ? Math.min(Math.max(0, atMinutes), untilMinutes === undefined ? LAST_START_MIN : 23 * 60 + 45)
      : isSameDay(day, now)
        ? Math.min((now.getHours() + 1) * 60, LAST_START_MIN)
        : DEFAULT_START_MIN;
  const end = Math.min(untilMinutes ?? start + DEFAULT_DURATION_MIN, 23 * 60 + 59);
  const date = format(day, DATE);
  return {
    title: "",
    location: "",
    allDay: false,
    startDate: date,
    startTime: hhmm(start),
    endDate: date,
    endTime: hhmm(end),
    timeZone,
    calendarId,
    recurrence: null,
    guests: [],
    meet: false,
    alert: "default",
    colorId: "",
    notes: "",
    attachments: [],
  };
}

export function defaultTaskDraft(
  day: Date | null,
  projectId: string | null,
  atMinutes?: number,
  untilMinutes?: number,
): TaskDraft {
  return {
    title: "",
    date: day ? format(day, DATE) : "",
    time: atMinutes === undefined ? "" : hhmm(atMinutes),
    minutes: atMinutes === undefined || untilMinutes === undefined ? null : untilMinutes - atMinutes,
    repeat: "",
    labels: [],
    priority: 1,
    projectId,
    notes: "",
  };
}

/** The guests whose addresses are known, without the user. */
export function guestEmails(event: CalendarEvent): string[] {
  return (event.attendees ?? []).flatMap((a) => (a.email && !a.me ? [a.email] : []));
}

/**
 * The "Edit event" form for an existing event, in this computer's time zone. Its alert is its own
 * first reminder (or none), else the calendar default. An occurrence of a series does not say how it
 * repeats: that stays as it is until the user picks something else.
 */
export function eventToDraft(event: CalendarEvent, timeZone: string): EventDraft {
  const lastDay = event.allDay ? addDays(event.end, -1) : event.end;
  const alert: Alert = event.ownReminders ? (event.reminders?.[0] ?? "none") : "default";
  return {
    title: event.title,
    location: event.location ?? "",
    allDay: event.allDay,
    startDate: format(event.start, DATE),
    startTime: format(event.start, TIME),
    endDate: format(Math.max(lastDay.getTime(), event.start.getTime()), DATE),
    endTime: format(event.end, TIME),
    timeZone,
    calendarId: event.calendarId,
    recurrence: event.recurring ? undefined : null,
    guests: guestEmails(event),
    meet: event.meet ?? false,
    alert,
    colorId: event.colorId ?? "",
    notes: event.description ?? "",
    attachments: [],
  };
}

/** The "Edit task" form for an existing task. */
export function taskToDraft(task: Task): TaskDraft {
  return {
    title: task.content,
    date: task.due ? format(task.due, DATE) : "",
    time: task.dueTime ? format(task.dueTime, TIME) : "",
    minutes: task.durationMinutes ?? null,
    repeat: task.dueString ?? "",
    labels: [...(task.labels ?? [])],
    priority: task.priority,
    projectId: task.projectId ?? null,
    notes: task.description ?? "",
  };
}

function at(date: string, time: string): Date {
  return parse(`${date} ${time}`, `${DATE} ${TIME}`, new Date());
}

/** Move the start, keeping the event's length (the end follows). Invalid input changes only the start. */
export function withStart(draft: EventDraft, startDate: string, startTime: string): EventDraft {
  const oldStart = at(draft.startDate, draft.startTime);
  const oldEnd = at(draft.endDate, draft.endTime);
  const newStart = at(startDate, startTime);
  if (!isValid(oldStart) || !isValid(oldEnd) || !isValid(newStart)) return { ...draft, startDate, startTime };
  const end = addMinutes(newStart, Math.max(differenceInMinutes(oldEnd, oldStart), 0));
  return { ...draft, startDate, startTime, endDate: format(end, DATE), endTime: format(end, TIME) };
}

function optional(text: string): string | undefined {
  return text.trim() || undefined;
}

function sameSet(a: readonly string[], b: readonly string[]): boolean {
  const key = (list: readonly string[]) => [...new Set(list.map((s) => s.toLowerCase()))].sort().join(" ");
  return key(a) === key(b);
}

/** `original`: the event being edited. What it already has (its guests, its Meet link) is left out. */
export function draftToEvent(draft: EventDraft, original?: CalendarEvent): Result<NewEventInput> {
  const title = draft.title.trim();
  if (!title) return { ok: false, error: t("Add a title") };
  if (!draft.calendarId) return { ok: false, error: t("Pick a calendar") };

  const base = {
    calendarId: draft.calendarId,
    title,
    location: optional(draft.location),
    timeZone: draft.timeZone,
    // Copies: the form's own lists keep changing.
    recurrence: draft.recurrence && { ...draft.recurrence, days: [...draft.recurrence.days] },
    guests: sameSet(draft.guests, original ? guestEmails(original) : []) ? undefined : [...draft.guests],
    meet: draft.meet === (original?.meet ?? false) ? undefined : draft.meet,
    alert: draft.alert,
    colorId: draft.colorId === (original?.colorId ?? "") ? undefined : draft.colorId,
    notes: optional(draft.notes),
    attachmentIds: draft.attachments.map((a) => a.id),
  };

  if (draft.allDay) {
    const first = parse(draft.startDate, DATE, new Date());
    const last = parse(draft.endDate, DATE, new Date());
    if (!isValid(first) || !isValid(last)) return { ok: false, error: t("Pick valid dates") };
    if (last < first) return { ok: false, error: t("End must be after start") };
    return {
      ok: true,
      value: { ...base, start: startOfDay(first), end: addDays(startOfDay(last), 1), allDay: true },
    };
  }

  const start = at(draft.startDate, draft.startTime);
  const end = at(draft.endDate, draft.endTime);
  if (!isValid(start) || !isValid(end)) return { ok: false, error: t("Pick a start and end time") };
  if (end <= start) return { ok: false, error: t("End must be after start") };
  return { ok: true, value: { ...base, start, end, allDay: false } };
}

export function draftToTask(draft: TaskDraft): Result<NewTaskInput> {
  const content = draft.title.trim();
  if (!content) return { ok: false, error: t("Add a title") };
  let due: Date | undefined;
  if (draft.date) {
    due = parse(draft.date, DATE, new Date());
    if (!isValid(due)) return { ok: false, error: t("Pick a valid date") };
  }
  const repeat = draft.repeat.trim();
  return {
    ok: true,
    value: {
      content,
      due,
      priority: draft.priority,
      projectId: draft.projectId ?? undefined,
      notes: optional(draft.notes),
      // A time or a repetition means nothing without a date.
      dueTime: (due && draft.time) || null,
      durationMinutes: due && draft.time ? draft.minutes : null,
      repeat: (due && repeat) || null,
      labels: [...draft.labels],
    },
  };
}

/** The event as it is, to save it with other times: nothing else counts as changed. */
export function eventInput(event: CalendarEvent): NewEventInput {
  return {
    calendarId: event.calendarId,
    title: event.title,
    location: event.location || undefined,
    start: event.start,
    end: event.end,
    allDay: event.allDay,
    timeZone: localTimeZone(),
    alert: event.ownReminders ? (event.reminders?.[0] ?? "none") : "default",
    notes: event.description || undefined,
    attachmentIds: [],
  };
}

/** The task as it is, to save it with another date. */
export function taskInput(task: Task): NewTaskInput {
  return {
    content: task.content,
    due: task.due,
    priority: task.priority,
    projectId: isRepository(task.projectId) ? undefined : (task.projectId ?? undefined),
    notes: task.description || undefined,
    dueTime: task.dueTime ? format(task.dueTime, TIME) : null,
    repeat: task.dueString ?? null,
    labels: [...(task.labels ?? [])],
  };
}

/** Put `event` on another day, or at another time: `start` keeps its length unless `end` is given. */
export function movedEvent(event: CalendarEvent, start: Date, allDay: boolean, end?: Date): NewEventInput {
  const input = eventInput(event);
  if (end) return { ...input, start, end, allDay };
  if (allDay && !event.allDay)
    return { ...input, start: startOfDay(start), end: addDays(startOfDay(start), 1), allDay };
  if (!allDay && event.allDay)
    return { ...input, start, end: addMinutes(start, DEFAULT_DURATION_MIN), allDay };
  if (allDay) {
    const days = differenceInCalendarDays(event.end, event.start);
    return { ...input, start: startOfDay(start), end: addDays(startOfDay(start), days), allDay };
  }
  return { ...input, start, end: addMinutes(start, differenceInMinutes(event.end, event.start)), allDay };
}
