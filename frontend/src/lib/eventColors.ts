import { serviceOf } from "./calendarAccounts";

/** The colors an event can have of its own, instead of its calendar's: Google Calendar's eleven. */
export const EVENT_COLORS: { id: string; name: string; hex: string }[] = [
  { id: "11", name: "Tomato", hex: "#d50000" },
  { id: "4", name: "Flamingo", hex: "#e67c73" },
  { id: "6", name: "Tangerine", hex: "#f4511e" },
  { id: "5", name: "Banana", hex: "#f6bf26" },
  { id: "2", name: "Sage", hex: "#33b679" },
  { id: "10", name: "Basil", hex: "#0b8043" },
  { id: "7", name: "Peacock", hex: "#039be5" },
  { id: "9", name: "Blueberry", hex: "#3f51b5" },
  { id: "1", name: "Lavender", hex: "#7986cb" },
  { id: "3", name: "Grape", hex: "#8e24aa" },
  { id: "8", name: "Graphite", hex: "#616161" },
];

/** What decides the color an event is drawn in. */
export interface Colored {
  calendarId: string;
  colorId?: string | null;
}

/** Only Google Calendar keeps a color for one event. */
export function hasOwnColors(calendarId: string): boolean {
  return calendarId !== "" && serviceOf(calendarId) === "google";
}

export function ownColor(event: Colored): string | null {
  return EVENT_COLORS.find((c) => c.id === event.colorId)?.hex ?? null;
}
