import { addDays, addHours, startOfDay } from "date-fns";
import { afterEach, describe, expect, it } from "vitest";
import { mockForecast } from "./mockWeather";
import { DEFAULT_SETTINGS, prefs } from "./prefs.svelte";
import type { CalendarEvent, WeatherHour } from "./types";
import {
  caughtEvent,
  chartEvents,
  chartHours,
  chartOf,
  daySummary,
  dayWeather,
  degrees,
  fallOf,
  hoursLeft,
  hourText,
  skyOf,
} from "./weather";

const now = new Date(2026, 11, 23, 13, 20);
const today = startOfDay(now);
const forecast = mockForecast(now, false);

const at = (h: number, day = today) => addHours(day, h);
const event = (title: string, start: Date, end: Date, more: Partial<CalendarEvent> = {}): CalendarEvent => ({
  id: title,
  calendarId: "c",
  title,
  start,
  end,
  allDay: false,
  responseStatus: "accepted",
  ...more,
});
/** A day with these chances of rain, from midnight. */
const day = (chances: number[], code = 61, temperature = 8): WeatherHour[] =>
  chances.map((rainChance, i) => ({ time: at(i), temperature, rainChance, code }));

afterEach(() => {
  Object.assign(prefs, structuredClone(DEFAULT_SETTINGS));
});

describe("the sky", () => {
  it("has a picture for every code", () => {
    const pictures = [0, 1, 2, 3, 45, 51, 67, 73, 80, 86, 95].map((code) => skyOf(code));
    expect(pictures.join(" ")).toBe("sun sun part cloud fog rain rain snow rain snow storm");
    expect([skyOf(0, false), skyOf(2, false), skyOf(61, false)]).toEqual(["moon", "part-night", "rain"]);
  });

  it("writes degrees with a true minus, and no minus zero", () => {
    expect([4.4, -2.6, -0.4].map(degrees)).toEqual(["4°", "−3°", "0°"]);
  });
});

describe("the summary of a day", () => {
  it("says when it rains", () => {
    expect(daySummary(day([0, 0, 60, 80, 0]), false)).toBe("Rain from 2 AM to 4 AM");
    expect(daySummary(day([0, 0, 60, 80]), false)).toBe("Rain from 2 AM");
    expect(daySummary(day([60, 80, 0]), false)).toBe("Rain until 2 AM");
    expect(daySummary(day([60, 80]), false)).toBe("Rain all day");
    expect(daySummary(day([60, 80]), true)).toBe("Rain for the rest of the day");
    expect(daySummary(day([60, 0, 0, 80, 0]), false)).toBe("Rain at times");
    expect(daySummary(day([0, 35]), false)).toBe("Rain is possible");
  });

  it("tells snow from rain, also when only the cold says so", () => {
    expect(daySummary(day([0, 70, 0], 73), false)).toBe("Snow from 1 AM to 2 AM");
    expect(fallOf(day([70], 3, -2)).snow).toBe(true);
    expect(fallOf(day([70], 61, 0)).snow).toBe(false);
  });

  it("calls only a day without clouds clear", () => {
    expect(daySummary(day([0, 0], 0), false)).toBe("Clear all day");
    expect(daySummary(day([0, 10], 3), false)).toBe("No rain expected");
  });

  it("leaves out the hours of today that are over", () => {
    const morning = day([90, 90, 0, 0]);
    const left = hoursLeft({ ...forecast, hours: morning }, today, at(2.5));
    expect(left).toHaveLength(2);
    expect(fallOf(left).chance).toBe(0);
  });
});

describe("the chart", () => {
  it("goes on from now, or from the morning of another day", () => {
    const hours = chartHours(forecast, today, now);
    expect(hours).toHaveLength(12);
    expect(hours[0].time).toEqual(at(13));
    expect(hours[0].temperature).toBe(forecast.temperature);
    expect(chartHours(forecast, addDays(today, 1), now)[0].time).toEqual(at(8, addDays(today, 1)));
  });

  it("stays inside its box, also when the temperature never changes", () => {
    for (const hours of [chartHours(forecast, today, now), day(Array(12).fill(0))]) {
      const { points } = chartOf(hours, 388, 84);
      expect(points.every((p) => p.x > 0 && p.x < 388 && p.y > 0 && p.y < 84)).toBe(true);
    }
    expect(chartOf([], 388, 84).line).toBe("");
  });

  it("has the events with a time, those at the same time in two rows", () => {
    const list = [
      event("Lab", at(14.5), at(16.25)),
      event("Call", at(15), at(16)),
      event("Third", at(15), at(16)),
      event("Over", at(9), at(12)),
      event("Holiday", today, addDays(today, 1), { allDay: true }),
    ];
    const placed = chartEvents(list, chartHours(forecast, today, now), 1200);
    expect(placed.map((p) => [p.event.title, p.lane])).toEqual([
      ["Lab", 0],
      ["Call", 1],
    ]);
    expect(placed[0].left).toBe(200);
  });

  it("warns about the first event that rain catches as it starts", () => {
    const hours = chartHours(forecast, today, now);
    const list = [event("Lab", at(14.5), at(18)), event("Gym", at(18.25), at(19.75))];
    expect(caughtEvent(list, hours, now)).toMatchObject({ event: { title: "Gym" }, snow: false });
    expect(caughtEvent(list.slice(0, 1), hours, now)).toBeNull();
    const begun = day(Array(12).fill(90));
    expect(caughtEvent([event("Now", at(0.1), at(3))], begun, at(0.5))).toBeNull();
  });

  it("reads an hour out", () => {
    prefs.timeFormat = "24h";
    expect(hourText({ time: at(17), temperature: 3, rainChance: 80, code: 61 }, false)).toBe(
      "17:00 · 3° · rain 80%",
    );
    expect(hourText({ time: at(13), temperature: 4, rainChance: null, code: 3 }, true)).toBe(
      "Now · 4° · dry",
    );
  });
});

it("knows the weather of the days ahead only", () => {
  expect(dayWeather(forecast, addDays(today, 6))?.high).toBe(7);
  expect(dayWeather(forecast, addDays(today, 7))).toBeUndefined();
  expect(dayWeather(null, today)).toBeUndefined();
});
