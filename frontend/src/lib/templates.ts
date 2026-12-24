/** Events filled in beforehand, all but their day. */
import { addMinutes, differenceInCalendarDays, differenceInMinutes, format, isValid, parse } from "date-fns";
import type { EventDraft } from "./eventDraft";
import type { Calendar, EventTemplate, Repeat } from "./types";

const DAY_MIN = 24 * 60;
/** As in Python's EventTemplate. */
const MAX_MINUTES = 31 * DAY_MIN;

function at(date: string, time: string): Date {
  return parse(`${date} ${time}`, "yyyy-MM-dd HH:mm", new Date());
}

/** `recurrence`: how it repeats, also when the form leaves that as it is. */
export function toTemplate(draft: EventDraft, name: string, recurrence: Repeat | null): EventTemplate {
  const start = at(draft.startDate, draft.allDay ? "00:00" : draft.startTime);
  const end = at(draft.endDate, draft.allDay ? "00:00" : draft.endTime);
  const known = isValid(start) && isValid(end);
  const length = draft.allDay
    ? (differenceInCalendarDays(end, start) + 1) * DAY_MIN
    : differenceInMinutes(end, start);
  return {
    id: "",
    name: name.trim(),
    title: draft.title.trim(),
    location: draft.location.trim(),
    allDay: draft.allDay,
    startTime: draft.allDay ? null : draft.startTime,
    minutes: known ? Math.min(Math.max(length, 0), MAX_MINUTES) : 60,
    calendarId: draft.calendarId,
    // The day it ends on belongs to this event only.
    recurrence: recurrence && { ...recurrence, days: [...recurrence.days], until: null },
    guests: [...draft.guests],
    meet: draft.meet,
    alert: draft.alert,
    colorId: draft.colorId,
    notes: draft.notes.trim(),
  };
}

/** What changes in the form. `keepTime`: its time was chosen before, in the grid. */
export function applyTemplate(
  draft: EventDraft,
  template: EventTemplate,
  calendars: readonly Calendar[],
  keepTime: boolean,
): Partial<EventDraft> {
  const startTime = (!keepTime && template.startTime) || draft.startTime;
  const from = at(draft.startDate, template.allDay ? "00:00" : startTime);
  const end = template.allDay
    ? addMinutes(from, Math.max(template.minutes, DAY_MIN) - DAY_MIN)
    : addMinutes(from, template.minutes);
  return {
    title: template.title,
    location: template.location,
    allDay: template.allDay,
    startTime,
    ...(isValid(end) && {
      endDate: format(end, "yyyy-MM-dd"),
      endTime: template.allDay ? draft.endTime : format(end, "HH:mm"),
    }),
    calendarId: calendars.some((c) => c.id === template.calendarId) ? template.calendarId : draft.calendarId,
    recurrence: template.recurrence && { ...template.recurrence, days: [...template.recurrence.days] },
    guests: [...template.guests],
    meet: template.meet,
    alert: template.alert,
    colorId: template.colorId,
    notes: template.notes,
  };
}
