import { expect, test } from "vitest";
import { defaultDraft, every } from "./eventDraft";
import { applyTemplate, toTemplate } from "./templates";
import type { Calendar } from "./types";

const DAY = new Date(2026, 11, 28);
const uni: Calendar = { id: "uni", name: "Uni", color: "#fff", canWrite: true };
const draft = (atMinutes = 600, until = 690) =>
  defaultDraft(DAY, DAY, "uni", "Europe/Vienna", atMinutes, until);

test("a template keeps all but the day", () => {
  const lesson = { ...draft(), title: "Lesson ", guests: ["ann@example.com"], colorId: "5" };
  const saved = toTemplate(lesson, " Lesson", { ...every("weekly"), until: "2027-02-01" });
  expect(saved).toMatchObject({ name: "Lesson", title: "Lesson", startTime: "10:00", minutes: 90 });
  expect(saved.recurrence?.until).toBeNull();

  const other = defaultDraft(new Date(2027, 0, 5), DAY, "", "Europe/Vienna");
  const filled = { ...other, ...applyTemplate(other, saved, [uni], false) };
  expect(filled).toMatchObject({
    title: "Lesson",
    startDate: "2027-01-05",
    startTime: "10:00",
    endDate: "2027-01-05",
    endTime: "11:30",
    calendarId: "uni",
    guests: ["ann@example.com"],
    colorId: "5",
  });
});

test("a time chosen in the grid stays, a calendar that is gone does not", () => {
  const saved = { ...toTemplate(draft(), "Late", null), calendarId: "gone" };
  const evening = draft(23 * 60, 23 * 60 + 30);
  expect(applyTemplate(evening, saved, [uni], true)).toMatchObject({
    startTime: "23:00",
    endDate: "2026-12-29",
    endTime: "00:30",
    calendarId: "uni",
  });
});

test("whole days keep their number", () => {
  const trip = { ...draft(), allDay: true, endDate: "2026-12-30" };
  const saved = toTemplate(trip, "Trip", null);
  expect(saved.minutes).toBe(3 * 24 * 60);
  const changes = applyTemplate({ ...draft(), startDate: "2027-01-10" }, saved, [uni], false);
  expect(changes).toMatchObject({ allDay: true, endDate: "2027-01-12" });
});
