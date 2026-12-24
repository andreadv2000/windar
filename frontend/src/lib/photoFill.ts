import { addDays, addMinutes, format, parse } from "date-fns";
import { type EventDraft, every, type TaskDraft } from "./eventDraft";
import { t } from "./i18n";
import type { PhotoReading } from "./types";

/** The parts of the form that fill in one after the other. */
export type FillField = "title" | "location" | "start" | "end" | "repeat" | "notes";

/** One moment of the animation: what changes in each tab. */
export interface FillStep {
  field: FillField;
  event?: Partial<EventDraft>;
  task?: Partial<TaskDraft>;
}

const DATE = "yyyy-MM-dd";
const TIME = "HH:mm";
const DEFAULT_DURATION_MIN = 60;

function at(date: string, time: string): Date {
  return parse(`${date} ${time}`, `${DATE} ${TIME}`, new Date());
}

type When = Pick<EventDraft, "allDay" | "startDate" | "startTime" | "endDate" | "endTime">;

/**
 * The event's dates and times, or null when the photo has none. A date without a time is all day; without
 * an end it lasts an hour; an end time before the start is on the next day.
 */
function eventWhen(draft: EventDraft, reading: PhotoReading): When | null {
  if (!reading.startDate && !reading.startTime) return null;
  const startDate = reading.startDate ?? draft.startDate;
  if (reading.allDay || !reading.startTime) {
    const endDate = reading.endDate && reading.endDate > startDate ? reading.endDate : startDate;
    return { allDay: true, startDate, startTime: draft.startTime, endDate, endTime: draft.endTime };
  }
  const { startTime } = reading;
  const start = at(startDate, startTime);
  const hourLater = addMinutes(start, DEFAULT_DURATION_MIN);
  let end = hourLater;
  if (reading.endTime) {
    end = at(reading.endDate ?? startDate, reading.endTime);
    if (end <= start) end = addDays(at(startDate, reading.endTime), 1);
    if (end <= start) end = hourLater;
  } else if (reading.endDate) {
    end = at(reading.endDate, format(hourLater, TIME));
    if (end <= start) end = hourLater;
  }
  return { allDay: false, startDate, startTime, endDate: format(end, DATE), endTime: format(end, TIME) };
}

function joined(...parts: (string | null)[]): string {
  return parts.filter((part) => part?.trim()).join("\n");
}

/**
 * How to fill in both tabs from a photo, in the order of the form; what the photo does not say is left
 * out. Notes already written stay above the new ones. A task has no place, so its notes get it.
 */
export function fillSteps(event: EventDraft, task: TaskDraft, reading: PhotoReading): FillStep[] {
  const steps: FillStep[] = [
    { field: "title", event: { title: reading.title }, task: { title: reading.title } },
  ];
  if (reading.location) steps.push({ field: "location", event: { location: reading.location } });

  const when = eventWhen(event, reading);
  if (when) {
    const { allDay, startDate, startTime, endDate, endTime } = when;
    steps.push({
      field: "start",
      event: { allDay, startDate, startTime },
      task: { date: startDate, ...(allDay ? {} : { time: startTime }) },
    });
    steps.push({ field: "end", event: { endDate, endTime } });
  }
  if (reading.recurrence) steps.push({ field: "repeat", event: { recurrence: every(reading.recurrence) } });

  const place = reading.location ? t`Location: ${reading.location}` : null;
  const taskNotes = joined(place, reading.notes);
  if (reading.notes || taskNotes) {
    steps.push({
      field: "notes",
      event: reading.notes ? { notes: joined(event.notes, reading.notes) } : undefined,
      task: { notes: joined(task.notes, taskNotes) },
    });
  }
  return steps;
}

/** The text as it is typed out: at most `frames` growing pieces, the last one whole. */
export function typed(text: string, frames: number): string[] {
  const letters = [...text]; // by character: never half an emoji
  const size = Math.max(1, Math.ceil(letters.length / frames));
  const pieces: string[] = [];
  for (let n = size; n < letters.length; n += size) pieces.push(letters.slice(0, n).join(""));
  return [...pieces, text];
}
