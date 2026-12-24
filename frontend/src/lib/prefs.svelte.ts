/** The user's settings, shared by everything a window shows: whatever reads them is redrawn on a change. */
import type { Calendar, DataSource, Settings } from "./types";

export const DEFAULT_SETTINGS: Settings = {
  theme: "system",
  refreshTaskbar: false,
  accent: "windar",
  language: "system",
  weekStart: "system",
  timeFormat: "system",
  dateFormat: "system",
  shortcuts: {},
  shortcutsOff: ["new-task", "open", "today", "search"],
  openingView: "week",
  weekNumbers: true,
  secondTimeZone: "",
  topBar: "full",
  defaultCalendar: "",
  defaultAlertMinutes: 10,
  refreshMinutes: 5,
  zoom: 1,
  edgeHide: true,
  autostart: false,
  windows: {
    language: "en",
    shortDate: "M/d/yyyy",
    hour24: false,
    weekStart: "monday",
    accentLight: "#005fb8",
    accentDark: "#60cdff",
  },
};

/** As in date-fns and Date.getDay(). */
export const WEEK_START_DAY = { sunday: 0, monday: 1, saturday: 6 } as const;

const injected = typeof window === "undefined" ? undefined : window.__WINDAR_SETTINGS__;
export const prefs: Settings = $state({ ...DEFAULT_SETTINGS, ...injected });

let pending = 0;

/** Settings that Windar sent. While a change of ours is being saved they may be older than what is shown. */
export function receiveSettings(settings: Settings): void {
  if (pending === 0) Object.assign(prefs, settings);
}

/** Follow changes made in the other windows and from the tray icon. */
export function listenToSettings(source: DataSource): void {
  window.__windarSettings = receiveSettings;
  if (window.__WINDAR_SETTINGS__) return;
  source.settings().then(receiveSettings, (err: unknown) => console.warn("settings not loaded", err));
}

/** Shown at once; what could not be saved goes back to what it was. */
export async function changeSettings(source: DataSource, changes: Partial<Settings>): Promise<void> {
  const before = Object.fromEntries(
    Object.keys(changes).map((key) => [key, prefs[key as keyof Settings]]),
  ) as Partial<Settings>;
  Object.assign(prefs, changes);
  pending++;
  let saved: Settings | null = null;
  try {
    saved = await source.changeSettings(changes);
  } catch (err) {
    Object.assign(prefs, before);
    throw err;
  } finally {
    pending--;
    if (saved) receiveSettings(saved);
  }
}

/** The calendar new events go to, unless another one is picked for them. */
export function newEventCalendar(calendars: readonly Calendar[]): Calendar | undefined {
  return calendars.find((c) => c.id === prefs.defaultCalendar) ?? calendars[0];
}
