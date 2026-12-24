import { expect, test } from "vitest";
import { periodRange } from "./exportPeriod";

const shown = { start: new Date(2026, 11, 21), end: new Date(2026, 11, 28) };
const cursor = new Date(2026, 11, 24);
const today = new Date(2026, 11, 24, 15, 30);

test("the days of each period", () => {
  expect(periodRange("shown", shown, cursor, today)).toEqual(shown);
  expect(periodRange("month", shown, cursor, today)).toEqual({
    start: new Date(2026, 11, 1),
    end: new Date(2027, 0, 1),
  });
  expect(periodRange("year", shown, cursor, today)).toEqual({
    start: new Date(2026, 0, 1),
    end: new Date(2027, 0, 1),
  });
  expect(periodRange("ahead", shown, cursor, today)).toEqual({
    start: new Date(2026, 11, 24),
    end: new Date(2027, 11, 24),
  });
});
