import { format, parse } from "date-fns";
import { localTimeZone } from "./eventDraft";
import { language } from "./i18n";
import type {
  Answer,
  AppForm,
  CalendarEvent,
  CalendarFile,
  CalendarLink,
  City,
  CommandDetail,
  ConnectionStatus,
  DataSource,
  DateRange,
  EventTemplate,
  Forecast,
  HelpTopic,
  LinkService,
  NewEventInput,
  NewTaskInput,
  PhotoReading,
  PhotoSource,
  PickedFile,
  PickedPhoto,
  Place,
  Project,
  Scope,
  SearchResult,
  SeriesInfo,
  Settings,
  ShapeRect,
  ShowOption,
  ShowOptions,
  SourceStatus,
  Task,
  WeatherDay,
  WeatherHour,
  WeatherReport,
  WidgetData,
  WindowAction,
} from "./types";

/** An event of a file: the parts of Python's NewEvent that are shown. */
interface RawFileEvent {
  title: string;
  start: string;
  end: string;
  allDay: boolean;
  location: string | null;
  rules: string[];
}

/** JSON shapes returned by src/wincal/bridge.py (dates as ISO strings). */
interface RawEvent extends Omit<CalendarEvent, "start" | "end"> {
  start: string;
  end: string;
}
interface RawTask extends Omit<Task, "due" | "dueTime"> {
  due: string | null;
  dueTime: string | null;
}
interface RawStatus extends Omit<SourceStatus, "updatedAt"> {
  updatedAt: string | null;
}
interface RawSnapshot extends Omit<WidgetData, "events" | "tasks" | "undated"> {
  events: RawEvent[];
  tasks: RawTask[];
  undated: RawTask[];
  status: RawStatus;
}

interface RawForecast extends Omit<Forecast, "fetchedAt" | "hours" | "days"> {
  fetchedAt: string;
  hours: (Omit<WeatherHour, "time"> & { time: string })[];
  days: (Omit<WeatherDay, "day" | "sunset"> & { day: string; sunset: string | null })[];
}

interface PyApi {
  load(start: string, end: string, force: boolean): Promise<RawSnapshot>;
  set_task_completed(taskId: string, completed: boolean): Promise<{ queued: boolean }>;
  create_event(payload: Record<string, unknown>): Promise<RawEvent>;
  create_task(payload: Record<string, unknown>): Promise<RawTask>;
  update_event(
    original: Record<string, unknown>,
    payload: Record<string, unknown>,
    scope: Scope,
  ): Promise<RawEvent>;
  delete_event(eventId: string, scope: Scope, notify: boolean): Promise<void>;
  answer_event(eventId: string, answer: Answer, scope: Scope): Promise<void>;
  event_series(eventId: string): Promise<SeriesInfo>;
  update_task(original: Record<string, unknown>, payload: Record<string, unknown>): Promise<RawTask>;
  delete_task(taskId: string): Promise<void>;
  undo(): Promise<string | null>;
  redo(): Promise<string | null>;
  clear_problems(): Promise<void>;
  search(query: string): Promise<{ events: RawEvent[]; tasks: RawTask[]; unavailable: string[] }>;
  todoist_labels(): Promise<string[]>;
  todoist_projects(): Promise<Project[]>;
  search_places(query: string): Promise<Place[]>;
  weather(
    timeZone: string,
    retry: boolean,
  ): Promise<Omit<WeatherReport, "forecast"> & { forecast: RawForecast | null }>;
  search_cities(query: string, language: string): Promise<City[]>;
  set_weather_city(city: City | null): Promise<void>;
  busy_times(
    emails: string[],
    start: string,
    end: string,
  ): Promise<Record<string, [string, string][] | null>>;
  templates(): Promise<EventTemplate[]>;
  save_template(template: EventTemplate): Promise<EventTemplate[]>;
  delete_template(id: string): Promise<EventTemplate[]>;
  export_events(start: string, end: string, calendarIds: string[], name: string): Promise<number | null>;
  export_event(event: Record<string, unknown>): Promise<boolean>;
  pick_attachments(): Promise<PickedFile[]>;
  photo_status(): Promise<{ connected: boolean }>;
  connect_claude(apiKey: string): Promise<void>;
  disconnect_claude(): Promise<void>;
  pick_photo(): Promise<PickedPhoto | null>;
  read_photo(photoId: string): Promise<PhotoReading>;
  connect_google(another: boolean, oneClick: boolean): Promise<unknown>;
  connect_microsoft(clientId: string): Promise<unknown>;
  connect_icloud(appleId: string, password: string): Promise<unknown>;
  sign_in_again(accountId: string): Promise<unknown>;
  connect_todoist(token: string): Promise<unknown>;
  connect_github(token: string): Promise<unknown>;
  start_github_sign_in(): Promise<{ code: string }>;
  finish_github_sign_in(): Promise<unknown>;
  choose_github_repositories(): Promise<void>;
  disconnect_github(): Promise<void>;
  github_repositories(): Promise<ShowOption[]>;
  forget_shown(keys: string[]): Promise<void>;
  connection_status(): Promise<ConnectionStatus>;
  show_options(): Promise<ShowOptions>;
  set_shown(key: string, shown: boolean): Promise<void>;
  choose_google_client_file(another: boolean): Promise<{ chosen: boolean }>;
  disconnect_account(accountId: string): Promise<void>;
  disconnect_todoist(): Promise<void>;
  add_calendar_link(name: string, url: string, color: string, service: LinkService): Promise<CalendarLink>;
  set_all_shown(keys: string[], shown: boolean): Promise<void>;
  remove_calendar_link(id: string): Promise<void>;
  open_help(topic: string): Promise<void>;
  read_calendar_file(
    timeZone: string,
  ): Promise<(Omit<CalendarFile, "events"> & { events: RawFileEvent[] }) | null>;
  import_events(
    fileId: string,
    calendarId: string,
    chosen: number[],
  ): Promise<{ added: number[]; problem: string | null }>;
  settings(): Promise<Settings>;
  change_settings(changes: Partial<Settings>): Promise<Settings>;
  open_folder(name: string): Promise<void>;
  open_main_window(day?: string): Promise<void>;
  open_form(action: string, day: string | null, taskId: string | null): Promise<void>;
  open_details(kind: string, id: string, day: string, top: number): Promise<void>;
  close_window(): Promise<void>;
  grow_window(height: number): Promise<void>;
  resize_widget(width: number, height: number): Promise<void>;
  set_shape(rects: ShapeRect[]): Promise<void>;
  window_control(action: WindowAction): Promise<void>;
  place_maximize_button(left: number, top: number, right: number, bottom: number): Promise<void>;
  open_link(url: string): Promise<void>;
}

declare global {
  interface Window {
    pywebview?: { api: PyApi };
    __WINCAL_NATIVE__?: boolean;
    __wincalRefresh?: () => Promise<void>;
    __wincalChanged?: (day: string | null) => Promise<void>;
    /** Called by the app when the zoom changes (tray icon › Size). */
    __wincalZoom?: (zoom: number) => void;
    /** Called by the app when a setting changed, in the Settings page or from the tray icon. */
    __windarSettings?: (settings: Settings) => void;
    /** Set by the app: the settings when the page was made. */
    __WINDAR_SETTINGS__?: Settings;
    /** Main window: a notification's "Open" shows this day (yyyy-MM-dd). */
    __windarShowDay?: (day: string) => void;
    /** Main window: asked for by the tray icon, the jump list, the shortcut or a file. */
    __windarCommand?: (command: CommandDetail) => void;
    /** Main window: maximized or restored. */
    __windarMaximized?: (maximized: boolean) => void;
    /** Main window: the mouse on its Maximize button, which only Windows sees. */
    __windarMaximizeButton?: (state: "" | "hover" | "press") => void;
    /** Set by the app in floating windows: what to show. */
    __WINCAL_VIEW__?: Record<string, string>;
  }
}

/** True inside the desktop app (built page flag, or ?native in the dev server URL). */
export function isNative(): boolean {
  return window.__WINCAL_NATIVE__ === true || new URLSearchParams(location.search).has("native");
}

/** 'YYYY-MM-DD' is a local day (all-day items); anything longer is an instant. */
export function parseWhen(value: string): Date {
  return value.length === 10 ? parse(value, "yyyy-MM-dd", new Date()) : new Date(value);
}

const day = (d: Date) => format(d, "yyyy-MM-dd");

/**
 * All-day: plain days, so no timezone shift. Timed: the wall-clock time without offset; Python reads
 * it in `timeZone`.
 */
export function eventPayload(input: NewEventInput): Record<string, unknown> {
  const when = (d: Date) => (input.allDay ? day(d) : format(d, "yyyy-MM-dd'T'HH:mm:ss"));
  return { ...input, start: when(input.start), end: when(input.end) };
}

function taskPayload(input: NewTaskInput): Record<string, unknown> {
  return { ...input, due: input.due ? day(input.due) : undefined };
}

/** An event as it was loaded, back in the form Python gave it. */
export function originalEvent(event: CalendarEvent): Record<string, unknown> {
  const when = (d: Date) => (event.allDay ? day(d) : d.toISOString());
  return { ...event, start: when(event.start), end: when(event.end) };
}

/** A task as it was loaded, back in the form Python gave it. */
export function originalTask(task: Task): Record<string, unknown> {
  return { ...task, due: task.due ? day(task.due) : null, dueTime: task.dueTime?.toISOString() ?? null };
}

function toEvent(raw: RawEvent): CalendarEvent {
  return { ...raw, start: parseWhen(raw.start), end: parseWhen(raw.end) };
}

function toTask(raw: RawTask): Task {
  return {
    ...raw,
    due: raw.due ? parseWhen(raw.due) : undefined,
    dueTime: raw.dueTime ? parseWhen(raw.dueTime) : undefined,
  };
}

function toForecast(raw: RawForecast): Forecast {
  return {
    ...raw,
    fetchedAt: parseWhen(raw.fetchedAt),
    hours: raw.hours.map((h) => ({ ...h, time: parseWhen(h.time) })),
    days: raw.days.map((d) => ({
      ...d,
      day: parseWhen(d.day),
      sunset: d.sunset ? parseWhen(d.sunset) : null,
    })),
  };
}

/** pywebview injects the API after the page starts: wait for it. */
function ready(): Promise<PyApi> {
  return new Promise((resolve) => {
    if (window.pywebview?.api) return resolve(window.pywebview.api);
    window.addEventListener("pywebviewready", () => resolve((window.pywebview as { api: PyApi }).api), {
      once: true,
    });
  });
}

/** Errors from Python arrive as JS Errors; keep their message, drop the traceback. */
async function call<T>(fn: (api: PyApi) => Promise<T>): Promise<T> {
  const api = await ready();
  try {
    return await fn(api);
  } catch (err) {
    const message =
      err instanceof Error ? err.message : String((err as { message?: string })?.message ?? err);
    throw new Error(message);
  }
}

export class PythonSource implements DataSource {
  async load(range: DateRange, force = false): Promise<WidgetData & { status: SourceStatus }> {
    const raw = await call((api) => api.load(day(range.start), day(range.end), force));
    return {
      calendars: raw.calendars,
      events: raw.events.map(toEvent),
      tasks: raw.tasks.map(toTask),
      undated: raw.undated.map(toTask),
      status: { ...raw.status, updatedAt: raw.status.updatedAt ? new Date(raw.status.updatedAt) : null },
    };
  }

  async setTaskCompleted(taskId: string, completed: boolean): Promise<void> {
    await call((api) => api.set_task_completed(taskId, completed));
  }

  async createEvent(input: NewEventInput): Promise<CalendarEvent> {
    return toEvent(await call((api) => api.create_event(eventPayload(input))));
  }

  async createTask(input: NewTaskInput): Promise<Task> {
    return toTask(await call((api) => api.create_task(taskPayload(input))));
  }

  async updateEvent(original: CalendarEvent, input: NewEventInput, scope: Scope): Promise<CalendarEvent> {
    return toEvent(
      await call((api) => api.update_event(originalEvent(original), eventPayload(input), scope)),
    );
  }

  async deleteEvent(eventId: string, scope: Scope, notify: boolean): Promise<void> {
    await call((api) => api.delete_event(eventId, scope, notify));
  }

  async answerEvent(eventId: string, answer: Answer, scope: Scope): Promise<void> {
    await call((api) => api.answer_event(eventId, answer, scope));
  }

  eventSeries(eventId: string): Promise<SeriesInfo> {
    return call((api) => api.event_series(eventId));
  }

  undo(): Promise<string | null> {
    return call((api) => api.undo());
  }

  redo(): Promise<string | null> {
    return call((api) => api.redo());
  }

  async clearProblems(): Promise<void> {
    await call((api) => api.clear_problems());
  }

  async search(query: string): Promise<SearchResult> {
    const raw = await call((api) => api.search(query));
    return { ...raw, events: raw.events.map(toEvent), tasks: raw.tasks.map(toTask) };
  }

  todoistLabels(): Promise<string[]> {
    return call((api) => api.todoist_labels());
  }

  async updateTask(original: Task, input: NewTaskInput): Promise<Task> {
    return toTask(await call((api) => api.update_task(originalTask(original), taskPayload(input))));
  }

  async deleteTask(taskId: string): Promise<void> {
    await call((api) => api.delete_task(taskId));
  }

  async todoistProjects(): Promise<Project[]> {
    return call((api) => api.todoist_projects());
  }

  async searchPlaces(query: string): Promise<Place[]> {
    return call((api) => api.search_places(query));
  }

  async weather(retry = false): Promise<WeatherReport> {
    const raw = await call((api) => api.weather(localTimeZone(), retry));
    return { ...raw, forecast: raw.forecast && toForecast(raw.forecast) };
  }

  searchCities(query: string): Promise<City[]> {
    return call((api) => api.search_cities(query, language()));
  }

  async setWeatherCity(city: City | null): Promise<void> {
    await call((api) => api.set_weather_city(city));
  }

  async busyTimes(emails: string[], range: DateRange): Promise<Record<string, DateRange[] | null>> {
    const { start, end } = range;
    const found = await call((api) => api.busy_times(emails, start.toISOString(), end.toISOString()));
    const spans = (list: [string, string][] | null) =>
      list?.map(([a, b]) => ({ start: new Date(a), end: new Date(b) }));
    return Object.fromEntries(Object.entries(found).map(([email, list]) => [email, spans(list) ?? null]));
  }

  templates(): Promise<EventTemplate[]> {
    return call((api) => api.templates());
  }

  saveTemplate(template: EventTemplate): Promise<EventTemplate[]> {
    return call((api) => api.save_template(template));
  }

  deleteTemplate(id: string): Promise<EventTemplate[]> {
    return call((api) => api.delete_template(id));
  }

  exportEvents(range: DateRange, calendarIds: string[], name: string): Promise<number | null> {
    return call((api) => api.export_events(day(range.start), day(range.end), calendarIds, name));
  }

  exportEvent(event: CalendarEvent): Promise<boolean> {
    return call((api) => api.export_event(originalEvent(event)));
  }

  async pickAttachments(): Promise<PickedFile[]> {
    return call((api) => api.pick_attachments());
  }

  readonly photos: PhotoSource = {
    connected: async () => (await call((api) => api.photo_status())).connected,
    connect: (apiKey) => call((api) => api.connect_claude(apiKey)),
    disconnect: () => call((api) => api.disconnect_claude()),
    pick: () => call((api) => api.pick_photo()),
    read: (photoId) => call((api) => api.read_photo(photoId)),
  };

  async connectGoogle(another: boolean, oneClick: boolean): Promise<void> {
    await call((api) => api.connect_google(another, oneClick));
  }

  async connectMicrosoft(clientId: string): Promise<void> {
    await call((api) => api.connect_microsoft(clientId));
  }

  async connectICloud(appleId: string, password: string): Promise<void> {
    await call((api) => api.connect_icloud(appleId, password));
  }

  async signInAgain(accountId: string): Promise<void> {
    await call((api) => api.sign_in_again(accountId));
  }

  async connectTodoist(token: string): Promise<void> {
    await call((api) => api.connect_todoist(token));
  }

  async connectGitHub(token: string): Promise<void> {
    await call((api) => api.connect_github(token));
  }

  async startGitHubSignIn(): Promise<string> {
    return (await call((api) => api.start_github_sign_in())).code;
  }

  async finishGitHubSignIn(): Promise<void> {
    await call((api) => api.finish_github_sign_in());
  }

  async chooseGitHubRepositories(): Promise<void> {
    await call((api) => api.choose_github_repositories());
  }

  async disconnectGitHub(): Promise<void> {
    await call((api) => api.disconnect_github());
  }

  githubRepositories(): Promise<ShowOption[]> {
    return call((api) => api.github_repositories());
  }

  async forgetShown(keys: string[]): Promise<void> {
    await call((api) => api.forget_shown(keys));
  }

  connectionStatus(): Promise<ConnectionStatus> {
    return call((api) => api.connection_status());
  }

  showOptions(): Promise<ShowOptions> {
    return call((api) => api.show_options());
  }

  async setShown(key: string, shown: boolean): Promise<void> {
    await call((api) => api.set_shown(key, shown));
  }

  async chooseGoogleClientFile(another: boolean): Promise<boolean> {
    return (await call((api) => api.choose_google_client_file(another))).chosen;
  }

  async disconnectAccount(accountId: string): Promise<void> {
    await call((api) => api.disconnect_account(accountId));
  }

  async disconnectTodoist(): Promise<void> {
    await call((api) => api.disconnect_todoist());
  }

  async setAllShown(keys: string[], shown: boolean): Promise<void> {
    await call((api) => api.set_all_shown(keys, shown));
  }

  addCalendarLink(name: string, url: string, color: string, service: LinkService): Promise<CalendarLink> {
    return call((api) => api.add_calendar_link(name, url, color, service));
  }

  async removeCalendarLink(id: string): Promise<void> {
    await call((api) => api.remove_calendar_link(id));
  }

  async openHelp(topic: HelpTopic): Promise<void> {
    await call((api) => api.open_help(topic));
  }

  async readCalendarFile(): Promise<CalendarFile | null> {
    const raw = await call((api) => api.read_calendar_file(localTimeZone()));
    if (!raw) return null;
    const events = raw.events.map(({ title, start, end, allDay, location, rules }) => ({
      title,
      start: parseWhen(start),
      end: parseWhen(end),
      allDay,
      location: location ?? undefined,
      repeats: rules.some((rule) => rule.startsWith("RRULE")),
    }));
    return { ...raw, events };
  }

  importEvents(fileId: string, calendarId: string, chosen: number[]) {
    return call((api) => api.import_events(fileId, calendarId, chosen));
  }

  settings(): Promise<Settings> {
    return call((api) => api.settings());
  }

  changeSettings(changes: Partial<Settings>): Promise<Settings> {
    return call((api) => api.change_settings(changes));
  }

  async openFolder(name: "settings" | "logs"): Promise<void> {
    await call((api) => api.open_folder(name));
  }

  async openMainWindow(d?: Date): Promise<void> {
    await call((api) => (d ? api.open_main_window(day(d)) : api.open_main_window()));
  }

  async openForm(form: AppForm): Promise<void> {
    const on = "day" in form && form.day ? day(form.day) : null;
    await call((api) => api.open_form(form.action, on, form.action === "edit-task" ? form.id : null));
  }

  async openDetails(kind: "event" | "task", id: string, d: Date, top: number): Promise<void> {
    await call((api) => api.open_details(kind, id, day(d), top));
  }

  async closeWindow(): Promise<void> {
    await call((api) => api.close_window());
  }

  async growWindow(height: number): Promise<void> {
    await call((api) => api.grow_window(height));
  }

  async setShape(rects: ShapeRect[]): Promise<void> {
    await call((api) => api.set_shape(rects));
  }
  async resizeWidget(width: number, height: number): Promise<void> {
    await call((api) => api.resize_widget(width, height));
  }

  async windowControl(action: WindowAction): Promise<void> {
    await call((api) => api.window_control(action));
  }

  async placeMaximizeButton(left: number, top: number, right: number, bottom: number): Promise<void> {
    await call((api) => api.place_maximize_button(left, top, right, bottom));
  }

  async openLink(url: string): Promise<void> {
    await call((api) => api.open_link(url));
  }
}
