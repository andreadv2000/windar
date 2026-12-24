import { describe, expect, it } from "vitest";
import {
  agendaHeading,
  agendaRows,
  allDayLanes,
  followDay,
  highlightParts,
  layoutColumns,
  layoutDay,
  search,
  searchGroups,
  stepCursor,
  undatedTree,
  viewHeading,
  viewRange,
  viewTitle,
} from "./calendarView";
import { daysInRange } from "./dates";
import type { CalendarEvent, Task } from "./types";

const d = (y: number, m: number, day: number, h = 0, min = 0) => new Date(y, m - 1, day, h, min);

function ev(
  id: string,
  start: Date,
  end: Date,
  allDay = false,
  over: Partial<CalendarEvent> = {},
): CalendarEvent {
  return { id, calendarId: "c", title: id, start, end, allDay, responseStatus: "accepted", ...over };
}

const task = (id: string, due: Date, dueTime?: Date): Task => ({
  id,
  content: id,
  due,
  dueTime,
  completed: false,
  priority: 1,
});

describe("viewRange and titles", () => {
  const tue = d(2026, 12, 15, 13);
  it("covers the shown days", () => {
    expect(viewRange("day", tue)).toEqual({ start: d(2026, 12, 15), end: d(2026, 12, 16) });
    expect(viewRange("week", tue)).toEqual({ start: d(2026, 12, 14), end: d(2026, 12, 21) });
    expect(viewRange("month", tue)).toEqual({ start: d(2026, 11, 30), end: d(2027, 1, 11) });
    expect(viewRange("year", tue)).toEqual({ start: d(2026, 1, 1), end: d(2027, 1, 1) });
  });
  it("reads like the design", () => {
    expect(viewTitle("week", tue)).toBe("Dec 14 – 20");
    expect(viewTitle("week", d(2026, 12, 30))).toBe("Dec 28, 2026 – Jan 3, 2027");
    expect(viewTitle("week", d(2026, 11, 30))).toBe("Nov 30 – Dec 6");
    expect(viewTitle("day", tue)).toBe("Tuesday, Dec 15, 2026");
    expect(viewTitle("month", tue)).toBe("December 2026");
    expect(viewTitle("year", tue)).toBe("2026");
  });
  it("steps by the view's unit", () => {
    expect(stepCursor("week", tue, 1)).toEqual(d(2026, 12, 22, 13));
    expect(stepCursor("month", d(2027, 1, 31), 1)).toEqual(d(2027, 2, 1));
    expect(stepCursor("year", tue, -1)).toEqual(d(2025, 1, 1));
  });
});

describe("layoutColumns", () => {
  it("puts overlapping items side by side and lets later ones reuse a free column", () => {
    const placed = layoutColumns([
      { item: "a", start: 600, end: 690 },
      { item: "b", start: 630, end: 720 },
      { item: "c", start: 700, end: 760 },
      { item: "d", start: 900, end: 960 },
    ]);
    const by = Object.fromEntries(placed.map((p) => [p.item, [p.column, p.columns]]));
    expect(by).toEqual({ a: [0, 2], b: [1, 2], c: [0, 2], d: [0, 1] });
  });
  it("gives very short items a readable height", () => {
    expect(layoutColumns([{ item: "x", start: 60, end: 65 }])[0].height).toBe(25);
  });
});

describe("layoutDay", () => {
  it("clips events crossing midnight and places timed tasks", () => {
    const day = d(2026, 12, 15);
    const placed = layoutDay(
      [ev("late", d(2026, 12, 14, 22), d(2026, 12, 15, 2)), ev("allday", day, d(2026, 12, 16), true)],
      [task("t", day, d(2026, 12, 15, 18)), task("untimed", day)],
      day,
    );
    expect(placed.map((p) => [p.item.kind, p.top, p.height])).toEqual([
      ["event", 0, 120],
      ["task", 1080, 30],
    ]);
  });
});

describe("allDayLanes", () => {
  const week = daysInRange(d(2026, 12, 14), d(2026, 12, 21));
  it("spans bars over their days and stacks overlaps", () => {
    const lanes = allDayLanes(
      [
        ev("trip", d(2026, 12, 16), d(2026, 12, 19), true),
        ev("deadline", d(2026, 12, 18), d(2026, 12, 19), true),
        ev("before", d(2026, 12, 10), d(2026, 12, 15), true),
      ],
      week,
    );
    const by = Object.fromEntries(lanes.map((l) => [l.item.id, [l.start, l.span, l.lane]]));
    expect(by).toEqual({ before: [0, 1, 0], trip: [2, 3, 0], deadline: [4, 1, 1] });
  });
});

describe("search", () => {
  it("matches every word in title or place, soonest first", () => {
    const hits = search(
      [
        ev("Gym", d(2026, 12, 20, 9), d(2026, 12, 20, 10), false, { location: "Sports center" }),
        ev("Lecture", d(2026, 12, 15, 10), d(2026, 12, 15, 11), false, { location: "Room 3" }),
      ],
      [task("Send report", d(2026, 12, 15))],
      "  sports GYM ",
    );
    expect(hits.map((h) => h.title)).toEqual(["Gym"]);
    expect(search([], [], " ")).toEqual([]);
    expect(search([], [task("Send report", d(2026, 12, 15))], "report")[0].detail).toBe("Todoist");
  });
});

describe("agendaHeading", () => {
  it("names the days around today and adds the year only when it differs", () => {
    const today = d(2026, 12, 15);
    const heading = (day: Date) => Object.values(agendaHeading(day, today));
    expect(heading(d(2026, 12, 14))).toEqual(["Yesterday", "Mon, Dec 14"]);
    expect(heading(d(2026, 12, 15))).toEqual(["Today", "Tue, Dec 15"]);
    expect(heading(d(2026, 12, 16))).toEqual(["Tomorrow", "Wed, Dec 16"]);
    expect(heading(d(2026, 12, 18))).toEqual(["Friday", "Dec 18"]);
    expect(heading(d(2027, 1, 4))).toEqual(["Monday", "Jan 4, 2027"]);
  });
});

describe("agendaRows", () => {
  const day = d(2026, 12, 23);
  const now = d(2026, 12, 23, 14, 20);
  const rows = (
    events: CalendarEvent[],
    tasks: { task: Task; overdue: boolean }[] = [],
    on = day,
    at = now,
  ) => agendaRows({ events, tasks }, on, at);

  it("puts overdue tasks first, then all day, then everything by time", () => {
    const list = rows(
      [ev("holiday", day, d(2026, 12, 24), true), ev("dinner", d(2026, 12, 23, 19), d(2026, 12, 23, 21))],
      [
        { task: task("late", d(2026, 12, 20)), overdue: true },
        { task: task("gifts", day), overdue: false },
        { task: task("train", day, d(2026, 12, 23, 17)), overdue: false },
      ],
    );
    expect(list.map(({ item }) => (item.kind === "event" ? item.event.id : item.task.id))).toEqual([
      "late",
      "holiday",
      "gifts",
      "train",
      "dinner",
    ]);
    expect(list.map((r) => [r.from, r.to])).toEqual([
      ["Overdue", "Dec 20"],
      ["All day", ""],
      ["All day", ""],
      ["5:00 PM", ""],
      ["7:00 PM", "9:00 PM"],
    ]);
  });

  it("tells what is over, on now, and still to come", () => {
    const list = rows([
      ev("over", d(2026, 12, 23, 9), d(2026, 12, 23, 10)),
      ev("now", d(2026, 12, 23, 13, 30), d(2026, 12, 23, 15, 30)),
      ev("next", d(2026, 12, 23, 18), d(2026, 12, 23, 19)),
    ]);
    expect(list.map((r) => [r.past, r.left])).toEqual([
      [true, ""],
      [false, "1 h 10 min"],
      [false, ""],
    ]);
  });

  it("numbers the days of long events, but not of one that only passes midnight", () => {
    const trip = [ev("trip", d(2026, 12, 22, 8), d(2026, 12, 24, 18))];
    const at = (on: Date) => rows(trip, [], on).map((r) => [r.from, r.to, r.part])[0];
    expect(at(d(2026, 12, 22))).toEqual(["8:00 AM", "", "Day 1 of 3"]);
    expect(at(day)).toEqual(["All day", "", "Day 2 of 3"]);
    expect(at(d(2026, 12, 24))).toEqual(["Until", "6:00 PM", "Day 3 of 3"]);
    const party = [ev("party", d(2026, 12, 23, 20), d(2026, 12, 24, 1))];
    expect(rows(party)[0]).toMatchObject({ from: "8:00 PM", to: "1:00 AM", part: "" });
    expect(rows(party, [], d(2026, 12, 24))[0]).toMatchObject({ from: "Until", to: "1:00 AM", part: "" });
  });
});

describe("viewHeading", () => {
  const today = d(2026, 12, 21); // a Monday
  const h = (mode: "day" | "week" | "month" | "year", cursor: Date) => viewHeading(mode, cursor, today);

  it("names the day, its month and how far it is", () => {
    expect(h("day", today)).toEqual({
      main: "Monday, 21",
      sub: "December 2026",
      badge: "Today",
      current: true,
      compact: "Mon, Dec 21",
    });
    expect(h("day", d(2026, 12, 17))).toMatchObject({
      main: "Thursday, 17",
      badge: "4 days ago",
      current: false,
    });
    expect(h("day", d(2027, 1, 5))).toMatchObject({
      sub: "January 2027",
      badge: "In 15 days",
      compact: "Tue, Jan 5, 2027",
    });
    expect(h("day", d(2026, 12, 22)).badge).toBe("Tomorrow");
    expect(h("day", d(2026, 6, 1)).badge).toBe("");
  });

  it("gives weeks their ISO number and both years when they span two", () => {
    expect(h("week", d(2026, 12, 23))).toEqual({
      main: "Dec 21 – 27",
      sub: "Week 52 · 2026",
      badge: "This week",
      current: true,
      compact: "W52 · Dec 21–27",
    });
    expect(h("week", d(2026, 12, 30))).toMatchObject({
      main: "Dec 28 – Jan 3",
      sub: "Week 53 · 2026 – 2027",
      badge: "Next week",
    });
    expect(h("week", d(2026, 12, 10)).badge).toBe("2 weeks ago");
  });

  it("titles months and years", () => {
    expect(h("month", d(2026, 12, 5))).toMatchObject({ main: "December", sub: "2026", badge: "This month" });
    expect(h("month", d(2026, 11, 5))).toMatchObject({
      main: "November",
      badge: "Last month",
      compact: "Nov 2026",
    });
    expect(h("year", d(2026, 3, 1))).toMatchObject({
      main: "2026",
      sub: "Week 52 of 53",
      badge: "This year",
    });
    expect(h("year", d(2024, 3, 1))).toMatchObject({
      main: "2024",
      sub: "52 weeks",
      badge: "",
      current: false,
    });
  });
});

describe("highlightParts", () => {
  it("marks every match of every word, case ignored", () => {
    expect(highlightParts("Photography photo", "PHOTO")).toEqual([
      { text: "Photo", hit: true },
      { text: "graphy ", hit: false },
      { text: "photo", hit: true },
    ]);
    expect(highlightParts("Gym", "")).toEqual([{ text: "Gym", hit: false }]);
  });
});

describe("tasks without a date", () => {
  const plain = (id: string, parentId?: string): Task => ({
    id,
    content: id,
    completed: false,
    priority: 1,
    parentId,
    description: "bring the <b>card</b>",
  });
  it("lists subtasks under their parent, and leaves out those of a dated task", () => {
    const dated = task("dated", d(2026, 12, 15));
    const list = undatedTree([plain("child", "top"), plain("top"), plain("elsewhere", "dated")], [dated]);
    expect(list.map((x) => [x.task.id, x.depth])).toEqual([
      ["top", 0],
      ["child", 1],
    ]);
  });
  it("are found by their notes, in a group of their own", () => {
    const hits = search([], [plain("a"), task("card", d(2026, 12, 10))], "card");
    const groups = searchGroups(hits, "all", d(2026, 12, 15));
    expect(groups.map((g) => g.label)).toEqual(["NO DATE", "PAST · THU, DEC 10"]);
  });
});

describe("search by people and labels", () => {
  it("finds an event by its guests and a task by its labels", () => {
    const party = {
      id: "e",
      calendarId: "c",
      title: "Party",
      start: d(2026, 12, 15, 9),
      end: d(2026, 12, 15, 10),
      allDay: false,
      responseStatus: "accepted" as const,
      attendees: [
        { name: "Ann Lee", email: "ann@example.com", organizer: false, responseStatus: "accepted" as const },
      ],
    };
    const labelled = { ...task("Read", d(2026, 12, 15)), labels: ["ann-club"] };
    expect(search([party], [labelled], "ann").map((h) => h.title)).toEqual(["Read", "Party"]);
  });
});

describe("clock changes", () => {
  it("places events by the clock", () => {
    // In Vienna 28 Mar 2027 has no 2:30; elsewhere this is a day like any other.
    const run = {
      id: "e",
      calendarId: "c",
      title: "Run",
      start: d(2027, 3, 28, 9),
      end: d(2027, 3, 28, 10),
      allDay: false,
      responseStatus: "accepted" as const,
    };
    expect(layoutDay([run], [], d(2027, 3, 28))[0]).toMatchObject({ top: 540, height: 60 });
  });
});

describe("searchGroups", () => {
  it("puts today and what is coming first, then the past, most recent first", () => {
    const today = d(2026, 12, 21, 15);
    const hits = search(
      [
        ev("Photo A", d(2026, 12, 16, 20), d(2026, 12, 16, 22)),
        ev("Photo B", d(2026, 12, 22, 20), d(2026, 12, 22, 22)),
        ev("Photo C", d(2026, 12, 21, 20), d(2026, 12, 21, 22)),
        ev("Photo D", d(2026, 12, 9, 20), d(2026, 12, 9, 22)),
      ],
      [task("Send photo list", d(2026, 12, 22))],
      "photo",
    );
    const groups = searchGroups(hits, "all", today);
    expect(groups.map((g) => g.label)).toEqual([
      "TODAY · MON, DEC 21",
      "TUE, DEC 22",
      "PAST · WED, DEC 16",
      "WED, DEC 9",
    ]);
    expect(groups[1].hits.map((h) => h.title)).toEqual(["Send photo list", "Photo B"]);
    expect(searchGroups(hits, "task", today).flatMap((g) => g.hits.map((h) => h.kind))).toEqual(["task"]);
  });
});

describe("three days, work week and agenda", () => {
  const wed = d(2026, 12, 23);

  it("show their days", () => {
    expect(viewRange("three", wed)).toEqual({ start: wed, end: d(2026, 12, 26) });
    expect(viewRange("workweek", wed)).toEqual({ start: d(2026, 12, 21), end: d(2026, 12, 26) });
    // On a weekend: the working days of the same week.
    expect(viewRange("workweek", d(2026, 12, 27)).start).toEqual(d(2026, 12, 21));
    expect(viewRange("agenda", wed)).toEqual({ start: d(2026, 12, 1), end: d(2027, 1, 1) });
  });

  it("move by as much as they show", () => {
    expect(stepCursor("three", wed, 1)).toEqual(d(2026, 12, 26));
    expect(stepCursor("workweek", wed, -1)).toEqual(d(2026, 12, 14));
    expect(stepCursor("agenda", wed, 1)).toEqual(d(2027, 1, 1));
  });

  it("say what they show", () => {
    expect(viewTitle("workweek", wed)).toBe("Dec 21 – 25");
    expect(viewHeading("three", wed, wed)).toMatchObject({
      main: "Dec 23 – 25",
      current: true,
      badge: "Today",
    });
    expect(viewHeading("workweek", wed, wed)).toMatchObject({ sub: "Week 52 · 2026", badge: "This week" });
  });

  it("skip the weekend when the arrows leave a work week", () => {
    const shown = viewRange("workweek", wed);
    expect(followDay("workweek", d(2026, 12, 26), shown)).toEqual(d(2026, 12, 28));
    expect(followDay("workweek", d(2026, 12, 20), shown)).toEqual(d(2026, 12, 18));
    expect(followDay("three", d(2026, 12, 26), shown)).toEqual(d(2026, 12, 26));
  });
});
