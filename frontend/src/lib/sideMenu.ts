/** What the side menu says: the calendars with a switch, how full they are, and how fresh the data is. */
import { differenceInMinutes } from "date-fns";
import { timeText } from "./dates";
import { isRepository } from "./github";
import { count, format, t } from "./i18n";
import type {
  CalendarEvent,
  ConnectionStatus,
  DateRange,
  ShowOption,
  ShowOptions,
  SourceStatus,
  Task,
} from "./types";

/** The keys an item can be hidden with (ShowOption.key): its calendar's, or its Todoist project's. */
/** ("google:" is for every account Windar signs in to.) */
export const eventKeys = (event: CalendarEvent): string[] => [
  `google:${event.calendarId}`,
  `ics:${event.calendarId}`,
  ...(isRepository(event.calendarId) ? [event.calendarId] : []),
];
export const taskKey = (task: Task): string =>
  isRepository(task.projectId) ? task.projectId : `todoist:project:${task.projectId}`;

export interface MenuLists {
  calendars: ShowOption[];
  /** Todoist's; what is chosen inside them (sections) stays as it is. */
  projects: ShowOption[];
  /** The ones chosen on GitHub. */
  repositories: ShowOption[];
}

/** `before`: what was known, for a service that cannot be reached right now. */
export function menuLists(options: ShowOptions, before: MenuLists | null, offline: boolean): MenuLists {
  let signedIn = [...(options.google ?? []), ...options.accounts];
  if (offline && before) {
    // An account that did not answer keeps its calendars.
    const answered = new Set(signedIn.map((o) => o.account));
    const old = before.calendars.filter((o) => o.key.startsWith("google:") && !answered.has(o.account));
    signedIn = [...signedIn, ...old];
  }
  return {
    calendars: [...signedIn, ...options.links],
    projects: options.todoist ?? (offline ? (before?.projects ?? []) : []),
    repositories: options.github ?? [],
  };
}

/** For each key, how many events and open tasks there are on the days of `range`. */
export function countItems(
  events: readonly CalendarEvent[],
  tasks: readonly Task[],
  range: DateRange,
): Map<string, number> {
  const counts = new Map<string, number>();
  const add = (key: string) => counts.set(key, (counts.get(key) ?? 0) + 1);
  for (const event of events) {
    if (event.start < range.end && event.end > range.start) for (const key of eventKeys(event)) add(key);
  }
  for (const task of tasks) {
    if (!task.completed && task.due && task.due >= range.start && task.due < range.end) add(taskKey(task));
  }
  return counts;
}

export function connectedServices(status: ConnectionStatus): number {
  const names = new Set<string>(status.links.map((l) => l.service));
  for (const { service, connected } of status.accounts)
    if (connected) names.add(service === "microsoft" ? "outlook" : service);
  return names.size + Number(status.todoist.connected) + Number(status.github.connected);
}

/** "Updated 3 minutes ago"; the time once it is more than an hour. */
export function updatedText(status: SourceStatus | null, now: Date): string {
  const at = status?.updatedAt;
  if (!at) return status?.offline ? t("Offline") : t("Not updated yet");
  const minutes = differenceInMinutes(now, at);
  let text = t`Updated ${format(at, "MMM d")}, ${timeText(at)}`;
  if (minutes < 1) text = t("Updated just now");
  else if (minutes < 60) text = t`Updated ${t`${count(minutes, "minute")} ago`}`;
  return status.offline ? `${t("Offline")} · ${text}` : text;
}
