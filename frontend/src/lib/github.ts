/** What comes from GitHub: Windar only reads it. A repository's calendar, and its key, is "github:owner/name". */
import type { Task } from "./types";

const PREFIX = "github:";

export const isRepository = (id: string | null | undefined): id is string => id?.startsWith(PREFIX) ?? false;

/** "owner/name", for a pull request to review; null for a task of Todoist. */
export function repositoryOf(task: Task): string | null {
  return isRepository(task.projectId) ? task.projectId.slice(PREFIX.length) : null;
}

/** It can be opened, but not completed, dated, changed or copied. */
export const isLocked = (task: Task): boolean => task.canModify === false;

/** Where a task is, for the quieter line under its title. */
export function taskPlace(task: Task, projectName: (id: string) => string): string {
  return repositoryOf(task) ?? ((task.projectId && projectName(task.projectId)) || "Todoist");
}

/** The site an event's own page is on. */
export const siteName = (link: string): string =>
  link.startsWith("https://github.com/") ? "GitHub" : "Google Calendar";
