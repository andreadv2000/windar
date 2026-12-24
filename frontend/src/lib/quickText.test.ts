import { afterEach, describe, expect, it } from "vitest";
import { defaultDraft, defaultTaskDraft } from "./eventDraft";
import { DEFAULT_SETTINGS, prefs } from "./prefs.svelte";
import { quickEvent, quickSummary, quickTask, readQuick } from "./quickText";

/** A Thursday, 10:20. */
const now = new Date(2026, 11, 24, 10, 20);
const base = defaultDraft(now, now, "c", "Europe/Vienna");

afterEach(() => void Object.assign(prefs, DEFAULT_SETTINGS));

/** "title | when | place" as the event form would have it; "-" = only a title. */
function event(text: string): string {
  const quick = readQuick(text, now, "event");
  if (!quick) return "-";
  const d = { ...base, ...quickEvent(base, quick, now) };
  const when = d.allDay
    ? `${d.startDate}${d.endDate === d.startDate ? "" : `/${d.endDate}`}`
    : `${d.startDate} ${d.startTime}-${d.endDate === d.startDate ? "" : `${d.endDate} `}${d.endTime}`;
  return [d.title, when, d.location].filter(Boolean).join(" | ");
}

describe("readQuick", () => {
  it.each([
    ["pranzo domani alle 13", "Pranzo | 2026-12-25 13:00-14:00"],
    ["Lunch tomorrow at 1pm", "Lunch | 2026-12-25 13:00-14:00"],
    ["cena domani sera", "Cena | 2026-12-25 20:00-21:00"],
    ["cena domani sera alle 8 @ Da Mario", "Cena | 2026-12-25 20:00-21:00 | Da Mario"],
    ["cena @ Da Mario venerdì alle 20:30", "Cena | 2026-12-25 20:30-21:30 | Da Mario"],
    ["Lezione lunedì dalle 9 alle 11.30", "Lezione | 2026-12-28 09:00-11:30"],
    ["Workshop next monday from 9 to 5", "Workshop | 2026-12-28 09:00-17:00"],
    ["Call 11-1pm", "Call | 2026-12-24 11:00-13:00"],
    ["Riunione alle 9 e mezza per 2 ore", "Riunione | 2026-12-24 09:30-11:30"],
    ["Review at 3 for 45 min", "Review | 2026-12-24 15:00-15:45"],
    ["Treno alle 06:10", "Treno | 2026-12-24 06:10-07:10"],
    ["Corsa domani mattina alle 6", "Corsa | 2026-12-25 06:00-07:00"],
    ["Festa sabato alle 22 fino alle 2", "Festa | 2026-12-26 22:00-2026-12-27 02:00"],
    ["Visita tra 3 giorni", "Visita | 2026-12-27"],
    ["Chiamare Anna tra 2 ore", "Chiamare Anna | 2026-12-24 12:20-13:20"],
    ["Compleanno di Anna 5 marzo", "Compleanno di Anna | 2027-03-05"],
    ["Conference Jan 5 to 9", "Conference | 2027-01-05/2027-01-09"],
    ["Ferie dal 28 dicembre al 3 gennaio", "Ferie | 2026-12-28/2027-01-03"],
    ["Lake trip on January 5th, 2027 for 3 days", "Lake trip | 2027-01-05/2027-01-07"],
    ["Dentista il 15 alle 9", "Dentista | 2027-01-15 09:00-10:00"],
    ["Pranzo a mezzogiorno", "Pranzo | 2026-12-24 12:00-13:00"],
  ])("understands %s", (text, expected) => {
    expect(event(text)).toBe(expected);
  });

  it.each([
    "Pranzo",
    "Domani",
    "Meeting with 3 people",
    "Chapter 9",
    "Call mom",
    "Mark's report",
    "Ann may come",
    "Sale e pepe",
  ])("leaves %s alone", (text) => {
    expect(event(text)).toBe("-");
  });

  it("reads numeric dates in the order of the settings", () => {
    prefs.dateFormat = "dmy";
    expect(event("Esame 5/2")).toBe("Esame | 2027-02-05");
    prefs.dateFormat = "mdy";
    expect(event("Exam 5/2")).toBe("Exam | 2027-05-02");
    expect(event("Exam 31/31")).toBe("-");
  });

  it("knows how things repeat", () => {
    const read = (text: string) => readQuick(text, now, "event")?.repeat;
    expect(read("Palestra ogni lunedì e giovedì alle 18")).toMatchObject({
      freq: "weekly",
      days: ["MO", "TH"],
    });
    expect(event("Palestra ogni lunedì e giovedì alle 18")).toBe("Palestra | 2026-12-28 18:00-19:00");
    expect(read("Pulizie ogni 2 settimane")).toMatchObject({ freq: "weekly", interval: 2, days: [] });
    expect(read("Standup every weekday at 9:15")).toMatchObject({ days: ["MO", "TU", "WE", "TH", "FR"] });
    expect(read("Affitto ogni mese")).toMatchObject({ freq: "monthly", interval: 1 });
  });

  it("keeps the time of the form when only a repetition is written", () => {
    expect(event("Stretching ogni giorno")).toBe("Stretching | 2026-12-24 11:00-12:00");
  });
});

describe("tasks", () => {
  const task = (text: string) => {
    const quick = readQuick(text, now, "task");
    return quick && quickTask(defaultTaskDraft(null, null), quick, now);
  };

  it("get a priority, labels and Todoist's own words for a repetition", () => {
    expect(task("Pagare affitto ogni mese p1 @casa")).toEqual({
      title: "Pagare affitto",
      date: "2026-12-24",
      repeat: "every month",
      priority: 4,
      labels: ["casa"],
    });
    expect(task("Water plants every monday and friday at 8am")).toMatchObject({
      title: "Water plants",
      date: "2026-12-25",
      time: "08:00",
      repeat: "every mon, fri",
    });
    expect(task("Comprare il pane")).toBeNull();
  });
});

describe("quickSummary", () => {
  it("says what was understood", () => {
    const quick = readQuick("pranzo domani alle 13 @ Da Mario", now, "event");
    expect(quick && quickSummary(quick, "event")).toBe("Fri, Dec 25 · 1:00 PM – 2:00 PM · Da Mario");
    prefs.language = "it";
    prefs.timeFormat = "24h";
    const gym = readQuick("palestra ogni lunedì alle 18", now, "event");
    expect(gym && quickSummary(gym, "event")).toBe("Lun 28 dic · 18:00 – 19:00 · Ogni settimana");
  });
});
