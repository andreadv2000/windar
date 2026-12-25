import { describe, expect, it } from "vitest";
import { connectedServices, countItems, menuLists, updatedText } from "./sideMenu";
import type { CalendarEvent, ShowOption, SourceStatus, Task } from "./types";

const at = (day: number, hour = 0) => new Date(2026, 11, day, hour);
const event = (calendarId: string, start: Date, end: Date) => ({ calendarId, start, end }) as CalendarEvent;
const task = (projectId: string, due?: Date, completed = false) => ({ projectId, due, completed }) as Task;
const option = (key: string, account?: string): ShowOption => ({
  key,
  name: key,
  color: null,
  shown: true,
  children: [],
  account,
});

it("counts what is on the days shown", () => {
  const counts = countItems(
    [event("uni", at(20, 22), at(21, 1)), event("uni", at(22, 9), at(22, 10)), event("uni", at(28), at(29))],
    [task("home", at(23)), task("home", at(24), true), task("home"), task("home", at(28))],
    { start: at(21), end: at(28) },
  );
  expect(counts.get("google:uni")).toBe(2);
  expect(counts.get("todoist:project:home")).toBe(1);
});

describe("menuLists", () => {
  const google = [option("google:a", "google")];
  const accounts: ShowOption[] = [];
  const links = [option("ics:b")];
  const before = {
    calendars: [...google, option("ics:old")],
    projects: [option("todoist:project:p")],
    repositories: [],
  };

  it("puts calendar links after Google's calendars", () => {
    expect(
      menuLists({ google, todoist: null, links, accounts, github: null, githubKinds: null }, null, false),
    ).toEqual({
      calendars: [...google, ...links],
      projects: [],
      repositories: [],
    });
  });

  it("keeps what was known while offline, but not after disconnecting", () => {
    const none = { google: null, todoist: null, links, accounts, github: null, githubKinds: null };
    expect(menuLists(none, before, true)).toEqual({
      calendars: [...google, ...links],
      projects: before.projects,
      repositories: [],
    });
    expect(menuLists(none, before, false)).toEqual({
      calendars: links,
      projects: [],
      repositories: [],
    });
  });

  it("keeps only the calendars of the account that did not answer", () => {
    const outlook = [option("google:microsoft-1:c", "microsoft-1")];
    const known = { calendars: [...google, ...outlook], projects: [], repositories: [] };
    const answer = { google, todoist: null, links: [], accounts, github: null, githubKinds: null };
    expect(menuLists(answer, known, true).calendars).toEqual([...google, ...outlook]);
  });
});

it("counts a service once, however many links it has", () => {
  const link = (service: "outlook" | "moodle") => ({ id: "", name: "", color: "", service });
  expect(
    connectedServices({
      google: { configured: true, connected: true, oneClick: false },
      microsoft: { oneClick: false },
      todoist: { connected: false, oneClick: false },
      github: { connected: true, oneClick: false, signedIn: false },
      links: [link("outlook"), link("outlook"), link("moodle")],
      accounts: [
        { id: "google", service: "google", name: "a", connected: true },
        { id: "google-2", service: "google", name: "b", connected: true },
        { id: "microsoft-1", service: "microsoft", name: "c", connected: true },
        { id: "icloud-1", service: "icloud", name: "d", connected: false },
      ],
    }),
  ).toBe(4);
});

it("says how fresh the data is", () => {
  const now = at(23, 12);
  const status = (minutes: number | null, offline = false) =>
    ({ updatedAt: minutes === null ? null : new Date(+now - minutes * 60_000), offline }) as SourceStatus;
  expect(updatedText(status(-1), now)).toBe("Updated just now");
  expect(updatedText(status(1), now)).toBe("Updated 1 minute ago");
  expect(updatedText(status(59), now)).toBe("Updated 59 minutes ago");
  expect(updatedText(status(120), now)).toBe("Updated Dec 23, 10:00 AM");
  expect(updatedText(status(5, true), now)).toBe("Offline · Updated 5 minutes ago");
  expect(updatedText(null, now)).toBe("Not updated yet");
});
