/** Pure helpers for the card that is carried along in a drag. */
import { startOfDay } from "date-fns";
import type { GridItem } from "./calendarView";
import type { Drop } from "./drag";
import { movedEvent } from "./eventDraft";

/** `item` as it will be when it is dropped there. */
export function itemAt(item: GridItem, { start, allDay, end }: Drop): GridItem {
  if (item.kind === "task") {
    const task = { ...item.task, due: startOfDay(start), dueTime: allDay ? undefined : start };
    return { kind: "task", task };
  }
  const moved = movedEvent(item.event, start, allDay, end);
  return { kind: "event", event: { ...item.event, start: moved.start, end: moved.end, allDay } };
}
