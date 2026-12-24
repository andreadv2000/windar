import { afterEach, describe, expect, it } from "vitest";
import { type GridItem, layoutDay } from "./calendarView";
import { DEFAULT_SETTINGS, prefs } from "./prefs.svelte";
import type { CalendarEvent, Task } from "./types";
import {
  columnAt,
  columnShares,
  freeGaps,
  hourScale,
  hourWindow,
  monthWeek,
  NIGHT_HEIGHT,
  spanTime,
  yearLoad,
  yearShade,
} from "./viewLayout";

const d = (day: number, h = 0, min = 0) => new Date(2026, 11, day, h, min);
const ev = (id: string, start: Date, end: Date, over: Partial<CalendarEvent> = {}): CalendarEvent => ({
  id,
  calendarId: "work",
  title: id,
  start,
  end,
  allDay: false,
  responseStatus: "accepted",
  ...over,
});
const allDay = (id: string, start: Date, end: Date) => ev(id, start, end, { allDay: true });
const task = (id: string, due: Date, completed = false): Task => ({
  id,
  content: id,
  due,
  completed,
  priority: 1,
});
const on = (day: Date, ...events: CalendarEvent[]) => ({ day, placed: layoutDay(events, [], day) });

afterEach(() => {
  Object.assign(prefs, structuredClone(DEFAULT_SETTINGS));
});

describe("columnShares", () => {
  it("makes one day wider and still fills the row", () => {
    const shares = columnShares(7, 2);
    expect(shares[2].width).toBeCloseTo(shares[0].width * 1.9);
    expect(shares[6].left + shares[6].width).toBeCloseTo(1);
    expect(columnShares(7, -1).every((s) => Math.abs(s.width - 1 / 7) < 1e-9)).toBe(true);
  });
  it("finds the day under the pointer", () => {
    const shares = columnShares(7, 2);
    for (const [i, s] of shares.entries()) expect(columnAt(shares, s.left + s.width / 2)).toBe(i);
    expect([columnAt(shares, -0.2), columnAt(shares, 1.3)]).toEqual([0, 6]);
  });
});

describe("hourWindow", () => {
  const day = d(22);
  it("shows 8 to 20, and more when something is outside", () => {
    expect(hourWindow([on(day)])).toEqual({ from: 480, to: 1200 });
    expect(hourWindow([on(day, ev("run", d(22, 6, 45), d(22, 7, 30)))])).toEqual({ from: 360, to: 1200 });
    expect(hourWindow([on(day, ev("dinner", d(22, 20), d(22, 21, 30)))])).toEqual({ from: 480, to: 1320 });
  });
  it("does not open the whole night for what goes on past midnight", () => {
    const party = ev("party", d(22, 21), d(23, 3));
    expect(hourWindow([on(day, party)])).toEqual({ from: 480, to: 24 * 60 });
    expect(hourWindow([on(d(23), party)])).toEqual({ from: 480, to: 1200 });
  });
});

describe("hourScale", () => {
  it("fills the room and folds the night into thin rows", () => {
    const scale = hourScale({ from: 480, to: 1200 }, 852);
    expect(scale.height).toBeCloseTo(852);
    expect(scale.y(480)).toBe(NIGHT_HEIGHT);
    expect(scale.y(0)).toBe(0);
    expect(scale.y(1440)).toBeCloseTo(852);
    for (const m of [480, 615, 1200]) expect(scale.minutes(scale.y(m))).toBeCloseTo(m);
  });
  it("keeps the folded hours out of the pointer's reach", () => {
    const scale = hourScale({ from: 480, to: 1200 }, 852);
    expect([scale.minutes(3), scale.minutes(850)]).toEqual([480, 1200]);
  });
  it("scrolls rather than squeezing the hours", () => {
    expect(hourScale({ from: 0, to: 1440 }, 300).height).toBe(24 * 40);
  });
});

describe("freeGaps", () => {
  it("finds an hour or more between events, overlaps included", () => {
    const { placed } = on(
      d(22),
      ev("a", d(22, 9), d(22, 12)),
      ev("b", d(22, 10), d(22, 11)),
      ev("c", d(22, 12, 30), d(22, 13)),
    );
    expect(freeGaps(placed, { from: 480, to: 1200 })).toEqual([
      { from: 480, to: 540 },
      { from: 780, to: 1200 },
    ]);
  });
});

describe("spanTime", () => {
  it("says no more than needed", () => {
    prefs.timeFormat = "12h";
    expect(spanTime(d(22, 9), d(22, 11))).toBe("9 – 11 AM");
    expect(spanTime(d(22, 9, 30), d(22, 13))).toBe("9:30 AM – 1 PM");
    expect(spanTime(d(22, 9, 30), d(22, 13), true)).toBe("9:30 – 1");
    prefs.timeFormat = "24h";
    expect(spanTime(d(22, 9), d(22, 11))).toBe("09:00 – 11:00");
  });
});

describe("monthWeek", () => {
  const week = Array.from({ length: 7 }, (_, i) => d(21 + i));
  const items = (n: number): GridItem[] =>
    Array.from({ length: n }, (_, i) => ({ kind: "task", task: task(`t${i}`, d(21)) }));

  it("draws what lasts days once, with the day's items below", () => {
    const trip = allDay("trip", d(22), d(25));
    const { bars, days } = monthWeek(week, [trip], 4, (day) => items(day.getDate() === 23 ? 2 : 0));
    expect(bars.map((b) => [b.start, b.span, b.lane])).toEqual([[1, 3, 0]]);
    expect(days[2]).toMatchObject({ taken: 1, more: 0 });
    expect(days[2].items).toHaveLength(2);
    expect(days[5].taken).toBe(0);
  });
  it("counts what there is no room for, bars too", () => {
    const bars = ["a", "b", "c", "d"].map((id) => allDay(id, d(21), d(22)));
    const laid = monthWeek(week, bars, 3, (day) => items(day.getDate() === 21 ? 2 : 5));
    expect(laid.bars).toHaveLength(2);
    expect(laid.days[0]).toMatchObject({ taken: 2, items: [], more: 4 });
    expect(laid.days[1].items).toHaveLength(2);
    expect(laid.days[1].more).toBe(3);
  });
});

describe("yearLoad", () => {
  const range = { start: new Date(2026, 0, 1), end: new Date(2027, 0, 1) };
  const events = [
    ev("a", d(22, 9), d(22, 11)),
    ev("b", d(22, 10), d(22, 12), { calendarId: "home" }),
    allDay("trip", d(31), new Date(2027, 0, 3)),
    ev("no", d(22, 15), d(22, 16), { responseStatus: "declined" }),
  ];
  it("counts hours once, days a trip touches, and open tasks", () => {
    const load = yearLoad(events, [task("t", d(22)), task("done", d(22), true)], range, null);
    expect(Object.fromEntries(load)).toEqual({
      "2026-12-22": { hours: 3, items: 3 },
      "2026-12-31": { hours: 0, items: 1 },
    });
  });
  it("counts one calendar only", () => {
    const load = yearLoad(events, [task("t", d(22))], range, "home");
    expect(Object.fromEntries(load)).toEqual({ "2026-12-22": { hours: 2, items: 1 } });
  });
  it("shades free days not at all and full days most", () => {
    expect(yearShade(undefined)).toBe(0);
    expect(yearShade({ hours: 2, items: 1 })).toBe(26);
    expect(yearShade({ hours: 14, items: 1 })).toBe(56);
  });
});
