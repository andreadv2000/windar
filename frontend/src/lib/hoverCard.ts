/** Pure helpers for the card that opens under the pointer: where it goes, and its times in full. */
import { isSameDay, isThisYear, subMilliseconds } from "date-fns";
import { formatTimeRange, timeText } from "./dates";
import { format, t } from "./i18n";
import type { CalendarEvent, Task } from "./types";

export interface Size {
  width: number;
  height: number;
}
export interface Box extends Size {
  left: number;
  top: number;
}

/** Kept free at the window's edges, in pixels. */
export const MARGIN = 8;

/** From `at` on, or back from its far edge where there is no room, and always inside `room`. */
function place(at: number, length: number, size: number, room: number): number {
  const start = at + size <= room - MARGIN ? at : at + length - size;
  return Math.max(MARGIN, Math.min(start, room - MARGIN - size));
}

/** Where a card opens to: over itself, as large as what it says (`content`) and inside the window. */
export function growBox(card: Box, content: Size, view: Size): Box {
  const width = Math.min(Math.max(card.width, content.width), view.width - 2 * MARGIN);
  const height = Math.min(Math.max(card.height, content.height), view.height - 2 * MARGIN);
  return {
    left: place(card.left, card.width, width, view.width),
    top: place(card.top, card.height, height, view.height),
    width,
    height,
  };
}

/** When an event starts and ends, with the dates when it lasts more than a day. */
export function wholeTime(event: CalendarEvent): string {
  const last = subMilliseconds(event.end, 1); // the end is exclusive
  const day = (d: Date) => format(d, "MMM d");
  if (last <= event.start || isSameDay(event.start, last))
    return event.allDay ? t("All day") : formatTimeRange(event.start, event.end);
  if (event.allDay) return `${day(event.start)} – ${day(last)}`;
  return `${day(event.start)}, ${timeText(event.start)} – ${day(event.end)}, ${timeText(event.end)}`;
}

/** "Due Tuesday, Dec 22 · 18:00"; empty without a date. */
export function wholeDue(task: Task): string {
  if (!task.due) return "";
  const day = format(task.due, isThisYear(task.due) ? "EEEE, MMM d" : "EEEE, MMM d, yyyy");
  return t`Due ${day}` + (task.dueTime ? ` · ${timeText(task.dueTime)}` : "");
}
