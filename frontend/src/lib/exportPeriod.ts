/** The days that can be saved in an .ics file. */
import { addMonths, startOfDay, startOfMonth, startOfYear } from "date-fns";
import { format, t } from "./i18n";
import type { DateRange } from "./types";

export type ExportPeriod = "shown" | "month" | "year" | "ahead";
export const EXPORT_PERIODS: ExportPeriod[] = ["shown", "month", "year", "ahead"];

export function periodRange(period: ExportPeriod, shown: DateRange, cursor: Date, today: Date): DateRange {
  if (period === "month") return { start: startOfMonth(cursor), end: startOfMonth(addMonths(cursor, 1)) };
  if (period === "year") return { start: startOfYear(cursor), end: startOfYear(addMonths(cursor, 12)) };
  if (period === "ahead") return { start: startOfDay(today), end: addMonths(startOfDay(today), 12) };
  return shown;
}

export function periodLabel(period: ExportPeriod, shownTitle: string, cursor: Date): string {
  if (period === "month") return format(cursor, "MMMM yyyy");
  if (period === "year") return format(cursor, "yyyy");
  if (period === "ahead") return t("The next 12 months");
  return t`On screen: ${shownTitle}`;
}
