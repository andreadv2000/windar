/** Which account a calendar belongs to, from its id: only the first Google account's have no prefix. */

export type CalendarService = "google" | "microsoft" | "icloud" | "link";

const PREFIX = /^((google|microsoft|icloud)-\d+|ics):/;

/** "google" for the first Google account, else "google-2", "microsoft-1", "icloud-1"… */
export function accountOf(calendarId: string): string {
  return PREFIX.exec(calendarId)?.[1] ?? "google";
}

export function serviceOf(calendarId: string): CalendarService {
  const account = accountOf(calendarId);
  return account === "ics" ? "link" : (account.replace(/-\d+$/, "") as CalendarService);
}

/** Outlook and iCloud write to the guests about every change; Google only when told to. */
export function alwaysEmails(calendarId: string): string | null {
  const service = serviceOf(calendarId);
  return service === "microsoft" ? "Outlook" : service === "icloud" ? "iCloud" : null;
}

/** Whether an event of calendar `from` can be moved to `to`: only between calendars of one Google account. */
export function canMove(from: string, to: string): boolean {
  return from === to || (accountOf(from) === accountOf(to) && serviceOf(from) === "google");
}
