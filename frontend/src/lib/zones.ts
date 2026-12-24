/** Times on the clock of another time zone. */
import { hour24, timeText } from "./dates";
import { format } from "./i18n";

const formats = new Map<string, Intl.DateTimeFormat>();

function partsIn(zone: string): Intl.DateTimeFormat {
  let known = formats.get(zone);
  if (!known) {
    const number = "numeric" as const;
    known = new Intl.DateTimeFormat("en-US", {
      timeZone: zone,
      hourCycle: "h23",
      year: number,
      month: number,
      day: number,
      hour: number,
      minute: number,
    });
    formats.set(zone, known);
  }
  return known;
}

/** What the clock and the calendar of `zone` show at `moment`, in a Date as if it were local time. */
export function inZone(moment: Date, zone: string): Date {
  const parts = Object.fromEntries(
    partsIn(zone)
      .formatToParts(moment)
      .map((p) => [p.type, Number(p.value)]),
  );
  return new Date(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute);
}

/** The label beside an hour: "3 PM", "15:00", or "3:30 PM" where the zones differ by half an hour. */
export function zoneHour(moment: Date, zone: string): string {
  const time = inZone(moment, zone);
  return hour24() || time.getMinutes() ? timeText(time) : format(time, "h a");
}

export function isZone(zone: string): boolean {
  try {
    partsIn(zone);
    return true;
  } catch {
    return false;
  }
}

/** The moment when the clock of `zone` shows `wall`. */
export function fromZone(wall: Date, zone: string): Date {
  let moment = wall;
  // Twice: the first step can cross a change of the clocks.
  for (let i = 0; i < 2; i++)
    moment = new Date(moment.getTime() + wall.getTime() - inZone(moment, zone).getTime());
  return moment;
}
