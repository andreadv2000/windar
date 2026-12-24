/** What the weather says about each day and its events, from the forecast of services/weather.py. */
import { addHours, isSameDay, startOfDay, startOfHour } from "date-fns";
import { t } from "./i18n";
import type { CalendarEvent, Forecast, WeatherDay, WeatherHour } from "./types";
import { shortTime } from "./viewLayout";

export type Sky = "sun" | "moon" | "part" | "part-night" | "cloud" | "fog" | "rain" | "snow" | "storm";

/** Hours in the chart. */
export const SLOTS = 12;
/** Where the chart of a day that is not today begins. */
const MORNING = 8;
/** From this chance on, in percent, rain is expected. */
export const LIKELY = 50;
/** From this chance on it is worth a mention. */
export const POSSIBLE = 30;
/** Falls as snow when the code does not say, in degrees. */
const FREEZING = 1;

const HOUR_MS = 3_600_000;

const isSnow = (code: number) => (code >= 71 && code <= 77) || code === 85 || code === 86;
/** Drizzle, rain, showers and thunderstorms. */
const isRain = (code: number) => (code >= 51 && code <= 67) || (code >= 80 && code <= 82) || code >= 95;

/** The picture of a WMO code (https://open-meteo.com/en/docs, "WMO Weather interpretation codes"). */
export function skyOf(code: number, isDay = true): Sky {
  if (code <= 1) return isDay ? "sun" : "moon";
  if (code === 2) return isDay ? "part" : "part-night";
  if (code === 45 || code === 48) return "fog";
  if (isSnow(code)) return "snow";
  if (code >= 95) return "storm";
  return isRain(code) ? "rain" : "cloud";
}

/** The same in words. */
export function skyText(code: number): string {
  if (code === 0) return t("Clear sky");
  if (code === 1) return t("Mostly clear");
  if (code === 2) return t("Partly cloudy");
  if (code === 45 || code === 48) return t("Fog");
  if (code === 56 || code === 57 || code === 66 || code === 67) return t("Freezing rain");
  if (code >= 51 && code <= 55) return t("Drizzle");
  if (isSnow(code)) return t("Snow");
  if (code >= 95) return t("Thunderstorm");
  if (code >= 80 && code <= 82) return t("Showers");
  return isRain(code) ? t("Rain") : t("Cloudy");
}

/** "4°", "−2°"; never "−0°". */
export function degrees(value: number): string {
  const whole = Math.round(value);
  return `${whole < 0 ? "−" : ""}${Math.abs(whole)}°`;
}

const chance = (hour: WeatherHour) => hour.rainChance ?? 0;
const snowy = (hour: WeatherHour) =>
  isSnow(hour.code) || (!isRain(hour.code) && hour.temperature <= FREEZING);

export function dayWeather(forecast: Forecast | null | undefined, day: Date): WeatherDay | undefined {
  return forecast?.days.find((d) => isSameDay(d.day, day));
}

/** The hours of `day`; of today, those that are not over. */
export function hoursLeft(forecast: Forecast, day: Date, now: Date): WeatherHour[] {
  const from = startOfHour(now);
  return forecast.hours.filter((h) => isSameDay(h.time, day) && h.time >= from);
}

export interface Fall {
  /** The highest chance of the hours, in percent. */
  chance: number;
  snow: boolean;
}

/** How likely rain or snow is in some hours, and which of the two. */
export function fallOf(hours: readonly WeatherHour[]): Fall {
  const top = Math.max(0, ...hours.map(chance));
  const wet = hours.filter((h) => chance(h) > 0 && chance(h) >= Math.min(top, LIKELY));
  return { chance: top, snow: wet.length > 0 && wet.filter(snowy).length * 2 > wet.length };
}

/** The day in a few words: "Rain from 5 PM to 9 PM". `hours`: those that are left of it. */
export function daySummary(hours: readonly WeatherHour[], isToday: boolean): string {
  const { chance: top, snow } = fallOf(hours);
  const wet = hours.flatMap((h, i) => (chance(h) >= LIKELY ? [i] : []));
  if (wet.length) {
    const first = wet[0];
    const last = wet[wet.length - 1];
    if (last - first + 1 > wet.length + 1) return snow ? t("Snow at times") : t("Rain at times");
    const from = shortTime(hours[first].time);
    const to = shortTime(addHours(hours[last].time, 1));
    const starts = first > 0;
    const ends = last < hours.length - 1;
    if (starts && ends) return snow ? t`Snow from ${from} to ${to}` : t`Rain from ${from} to ${to}`;
    if (starts) return snow ? t`Snow from ${from}` : t`Rain from ${from}`;
    if (ends) return snow ? t`Snow until ${to}` : t`Rain until ${to}`;
    if (isToday) return snow ? t("Snow for the rest of the day") : t("Rain for the rest of the day");
    return snow ? t("Snow all day") : t("Rain all day");
  }
  if (top >= POSSIBLE) return snow ? t("Snow is possible") : t("Rain is possible");
  if (!isToday && hours.length && hours.every((h) => h.code <= 1)) return t("Clear all day");
  return snow && top > 0 ? t("No snow expected") : t("No rain expected");
}

/** The hours of the chart: from now on, or from the morning of another day. */
export function chartHours(forecast: Forecast, day: Date, now: Date, offline = false): WeatherHour[] {
  const today = isSameDay(day, now);
  const from = today ? startOfHour(now) : new Date(startOfDay(day).setHours(MORNING));
  const hours = forecast.hours.filter((h) => h.time >= from).slice(0, SLOTS);
  // The first one is now: with the temperature measured now, the same as above the chart.
  if (today && !offline && hours.length) hours[0] = { ...hours[0], temperature: forecast.temperature };
  return hours;
}

export interface Chart {
  /** Of each hour, in pixels. */
  points: { x: number; y: number }[];
  /** SVG paths: the temperatures, and the area under them. */
  line: string;
  area: string;
}

/** The temperatures as a soft line, in a box of this size. */
export function chartOf(hours: readonly WeatherHour[], width: number, height: number): Chart {
  const step = width / SLOTS;
  const values = hours.map((h) => h.temperature);
  const low = Math.min(...values) - 1;
  const span = Math.max(...values) + 1 - low;
  const top = height * 0.14;
  const room = height * 0.57;
  const points = values.map((v, i) => ({ x: step * (i + 0.5), y: top + room * (1 - (v - low) / span) }));
  if (!points.length) return { points, line: "", area: "" };
  const n = (value: number) => value.toFixed(1);
  let line = `M${n(points[0].x)} ${n(points[0].y)}`;
  for (let i = 1; i < points.length; i++) {
    const [a, b] = [points[i - 1], points[i]];
    const middle = n((a.x + b.x) / 2);
    line += ` C${middle} ${n(a.y)} ${middle} ${n(b.y)} ${n(b.x)} ${n(b.y)}`;
  }
  const last = points[points.length - 1];
  return { points, line, area: `${line} L${n(last.x)} ${height} L${n(points[0].x)} ${height} Z` };
}

export interface ChartEvent {
  event: CalendarEvent;
  left: number;
  width: number;
  lane: number;
}

/** Events at the same time are one under the other, in this many rows at most. */
const MAX_LANES = 2;

/** The events with a time along the hours of the chart. */
export function chartEvents(
  events: readonly CalendarEvent[],
  hours: readonly WeatherHour[],
  width: number,
): ChartEvent[] {
  if (!hours.length) return [];
  const step = width / SLOTS;
  const start = +hours[0].time;
  const end = +hours[hours.length - 1].time + HOUR_MS;
  const at = (time: Date) => ((+time - start) / HOUR_MS + 0.5) * step;
  const free = Array<number>(MAX_LANES).fill(0);
  const placed: ChartEvent[] = [];
  for (const event of upcoming(events, start, end)) {
    const left = Math.max(0, at(event.start));
    const right = Math.min(width, at(event.end));
    const lane = free.findIndex((until) => until <= left);
    if (right - left < 4 || lane === -1) continue;
    free[lane] = right;
    placed.push({ event, left, width: right - left - 2, lane });
  }
  return placed;
}

function upcoming(events: readonly CalendarEvent[], start: number, end: number): CalendarEvent[] {
  return events
    .filter((e) => !e.allDay && e.responseStatus !== "declined" && +e.end > start && +e.start < end)
    .sort((a, b) => +a.start - +b.start);
}

/** The first event of the hours shown that rain or snow is likely to catch as it starts. */
export function caughtEvent(
  events: readonly CalendarEvent[],
  hours: readonly WeatherHour[],
  now: Date,
): { event: CalendarEvent; snow: boolean } | null {
  if (!hours.length) return null;
  const end = +hours[hours.length - 1].time + HOUR_MS;
  for (const event of upcoming(events, +hours[0].time, end)) {
    if (event.start < now) continue;
    const hour = hours.find((h) => event.start >= h.time && +event.start < +h.time + HOUR_MS);
    if (hour && chance(hour) >= LIKELY) return { event, snow: snowy(hour) };
  }
  return null;
}

/** An hour in words: "5 PM · 3° · rain 80%". */
export function hourText(hour: WeatherHour, isNow: boolean): string {
  const said = Math.round(chance(hour));
  const fall = said === 0 ? t("dry") : snowy(hour) ? t`snow ${said}%` : t`rain ${said}%`;
  return [isNow ? t("Now") : shortTime(hour.time), degrees(hour.temperature), fall].join(" · ");
}
