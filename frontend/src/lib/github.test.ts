import { describe, expect, it } from "vitest";
import { search } from "./calendarView";
import { taskInput } from "./eventDraft";
import { isLocked, repositoryOf, siteName, taskPlace } from "./github";
import { MockSource } from "./mockSource";
import { countItems, eventKeys, menuLists, taskKey } from "./sideMenu";
import { WidgetState } from "./state.svelte";
import type { CalendarEvent, Task } from "./types";

const review: Task = {
  id: "github:anna/windar:pull:7",
  content: "Add GitHub",
  completed: false,
  priority: 1,
  projectId: "github:anna/windar",
  link: "https://github.com/anna/windar/pull/7",
  canModify: false,
};
const own: Task = { id: "1", content: "Gym", completed: false, priority: 1, projectId: "p" };

describe("a review asked on GitHub", () => {
  it("is named after its repository, a task of Todoist after its project", () => {
    expect([repositoryOf(review), repositoryOf(own)]).toEqual(["anna/windar", null]);
    expect(taskPlace(review, () => "")).toBe("anna/windar");
    expect(taskPlace(own, () => "Home")).toBe("Home");
    expect(taskPlace(own, () => "")).toBe("Todoist");
  });

  it("can only be read", () => {
    expect([isLocked(review), isLocked(own)]).toEqual([true, false]);
  });

  it("is hidden with its repository", () => {
    expect(taskKey(review)).toBe("github:anna/windar");
    expect(taskKey(own)).toBe("todoist:project:p");
  });

  it("does not give a Todoist task its repository as a project", () => {
    expect(taskInput(review).projectId).toBeUndefined();
  });

  it("says where it was found", () => {
    expect(search([], [review, own], "a").map((h) => h.detail)).toEqual(["GitHub"]);
  });

  it("is neither completed nor given a date", async () => {
    const source = new MockSource();
    const asked: string[] = [];
    source.setTaskCompleted = async () => void asked.push("complete");
    source.updateTask = async (task) => {
      asked.push("update");
      return task;
    };
    const widget = new WidgetState(source);
    widget.undated = [review];
    await widget.toggleTask(review.id);
    await widget.scheduleTask(review, new Date(2026, 11, 24));
    expect(asked).toEqual([]);
    expect(widget.undated).toEqual([review]);
  });
});

it("counts what is in a repository", () => {
  const event = {
    calendarId: "github:anna/windar",
    start: new Date(2026, 11, 20),
    end: new Date(2026, 11, 21),
  } as CalendarEvent;
  expect(eventKeys(event)).toContain("github:anna/windar");
  const range = { start: new Date(2026, 11, 1), end: new Date(2027, 0, 1) };
  expect(countItems([event], [], range).get("github:anna/windar")).toBe(1);
});

it("lists the chosen repositories in the menu", () => {
  const option = { key: "github:a/b", name: "a/b", color: null, shown: true, children: [] };
  const none = { google: null, todoist: null, links: [], accounts: [], githubKinds: null };
  expect(menuLists({ ...none, github: [option] }, null, false).repositories).toEqual([option]);
  expect(menuLists({ ...none, github: null }, null, false).repositories).toEqual([]);
});

it("names the site of a link", () => {
  expect(siteName("https://github.com/a/b/pull/1")).toBe("GitHub");
  expect(siteName("https://www.google.com/calendar/event?eid=x")).toBe("Google Calendar");
});
