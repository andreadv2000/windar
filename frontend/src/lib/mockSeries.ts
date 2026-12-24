import { addDays, addMonths, addYears, differenceInCalendarDays, format, startOfDay } from "date-fns";
import { weekdayOf } from "./eventDraft";
import type { DateRange, Repeat } from "./types";

/** The days a repetition starting on `first` falls on, up to `range.end`. Only for the fake data. */
export function repeatDays(repeat: Repeat, first: Date, range: DateRange): Date[] {
  const start = startOfDay(first);
  const days: Date[] = [];
  let count = 0;
  /** False once the repetition is over. */
  const add = (day: Date): boolean => {
    if (day < start) return true;
    if (day >= range.end || (repeat.until && format(day, "yyyy-MM-dd") > repeat.until)) return false;
    if (repeat.count && count >= repeat.count) return false;
    count++;
    if (day >= addDays(range.start, -31)) days.push(day);
    return true;
  };
  const MAX_STEPS = 5000;
  if (repeat.freq === "weekly") {
    const wanted = repeat.days.length ? repeat.days : [weekdayOf(start)];
    const monday = addDays(start, -((start.getDay() + 6) % 7));
    for (let i = 0; i < MAX_STEPS; i++) {
      const day = addDays(monday, i);
      const week = Math.floor(differenceInCalendarDays(day, monday) / 7);
      if (week % repeat.interval === 0 && wanted.includes(weekdayOf(day)) && !add(day)) break;
    }
    return days;
  }
  const nth = Math.floor((start.getDate() - 1) / 7);
  for (let i = 0; i < MAX_STEPS; i++) {
    const n = i * repeat.interval;
    let day = repeat.freq === "daily" ? addDays(start, n) : addMonths(start, n);
    if (repeat.freq === "yearly") day = addYears(start, n);
    if (repeat.freq === "monthly" && repeat.onWeekday) {
      const month = new Date(day.getFullYear(), day.getMonth(), 1);
      day = addDays(month, ((start.getDay() - month.getDay() + 7) % 7) + nth * 7);
      if (day.getMonth() !== month.getMonth()) day = addDays(day, -7);
    }
    if (!add(day)) break;
  }
  return days;
}
