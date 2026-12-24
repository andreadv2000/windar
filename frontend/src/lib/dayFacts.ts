/** The lines beside the widget's big date. */
import { differenceInCalendarDays } from "date-fns";
import { isAllDayLike } from "./calendarView";
import type { DayTask } from "./dates";
import { count, t } from "./i18n";
import { dayLoad, hoursText } from "./miniMonth";
import type { CalendarEvent } from "./types";

export interface DayFacts {
  /** "Today", "In 3 days". */
  when: string;
  /** "2.5 h planned", or the event that takes the whole day. */
  planned: string;
  /** Open tasks due. */
  due: number;
}

function whenText(day: Date, today: Date): string {
  const away = differenceInCalendarDays(day, today);
  if (away === 0) return t("Today");
  if (away === 1) return t("Tomorrow");
  if (away === -1) return t("Yesterday");
  const days = count(Math.abs(away), "day");
  return away > 0 ? t`In ${days}` : t`${days} ago`;
}

/** `known`: the day is loaded. */
export function dayFacts(
  items: { events: readonly CalendarEvent[]; tasks: readonly DayTask[] },
  day: Date,
  today: Date,
  known: boolean,
): DayFacts {
  const when = whenText(day, today);
  if (!known) return { when, planned: t("Not loaded yet"), due: 0 };
  const { hours, due } = dayLoad(items, day, () => "");
  const whole = items.events.find((e) => e.responseStatus !== "declined" && isAllDayLike(e));
  const planned = hours ? t`${hoursText(hours)} planned` : (whole?.title ?? t("Nothing planned"));
  return { when, planned, due };
}
