/** Made-up weather for developing the UI in a browser: the week of the mockup. */
import { addDays, addHours, differenceInCalendarDays, startOfDay } from "date-fns";
import type { City, Forecast } from "./types";

export function mockCities(name: string): City[] {
  if (name.length < 2 || name === "nowhere") return [];
  const at = { latitude: 47.8, longitude: 13.04 };
  return [
    { name, region: "Sample Region", country: "Austria", ...at },
    { name: `${name} offline`, region: null, country: "Germany", ...at },
  ];
}

/** Code of the day, low, high, wind, and rain or snow: from, to (hours), chance, code. */
const DAYS: [number, number, number, number, [number, number, number, number]?][] = [
  [2, 1, 4, 14, [17, 21, 80, 61]],
  [73, -2, 2, 9, [10, 14, 70, 73]],
  [0, -4, 3, 6],
  [3, 0, 4, 11, [8, 19, 15, 3]],
  [71, -3, 1, 12, [16, 22, 60, 71]],
  [0, -2, 5, 7],
  [63, 2, 7, 21, [6, 15, 85, 63]],
];

export function mockForecast(now: Date, old: boolean): Forecast {
  const today = startOfDay(now);
  const end = addDays(today, DAYS.length);
  const hours: Forecast["hours"] = [];
  for (let time = today; time < end; time = addHours(time, 1)) {
    const [code, low, high, , wet] = DAYS[differenceInCalendarDays(time, today)];
    const h = time.getHours();
    const raining = wet !== undefined && h >= wet[0] && h < wet[1];
    hours.push({
      time,
      temperature: low + (high - low) * Math.max(0, Math.cos(((h - 14) / 20) * Math.PI)) ** 1.5,
      rainChance: raining ? wet[2] : 0,
      code: raining ? wet[3] : Math.min(code, 3),
    });
  }
  return {
    fetchedAt: old ? addHours(now, -5) : now,
    temperature: 4,
    feelsLike: 1,
    code: 2,
    isDay: now.getHours() >= 8 && now.getHours() < 16,
    wind: 14,
    hours,
    days: DAYS.map(([code, low, high, wind], i) => {
      const day = addDays(today, i);
      return { day, code, low, high, wind, sunset: new Date(addHours(day, 16).getTime() + 17 * 60_000) };
    }),
  };
}
