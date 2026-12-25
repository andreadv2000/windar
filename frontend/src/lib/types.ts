export interface Calendar {
  id: string;
  name: string;
  color: string;
  /** False for subscribed or shared read-only calendars: no new events there. */
  canWrite: boolean;
}

export type ResponseStatus = "accepted" | "tentative" | "needsAction" | "declined";

/** A guest of a Google event. */
export interface Attendee {
  name: string;
  responseStatus: ResponseStatus;
  organizer: boolean;
  email?: string | null;
  /** The user. */
  me?: boolean;
}

export interface CalendarEvent {
  id: string;
  calendarId: string;
  title: string;
  location?: string;
  /** Start instant. For all-day events: local midnight of the first day. */
  start: Date;
  /** End instant, exclusive. For all-day events: local midnight after the last day. */
  end: Date;
  allDay: boolean;
  responseStatus: ResponseStatus;
  /** The event in Google Calendar's web app, or on GitHub. */
  link?: string | null;
  /** Minutes before the start at which the app notifies. */
  reminders?: number[];
  /** The reminders are the event's own, not its calendar's default ones. */
  ownReminders?: boolean;
  description?: string | null;
  /** One occurrence of a repeating series. */
  recurring?: boolean;
  /** Organizer first. */
  attendees?: Attendee[];
  /** Titles of the attached files. */
  attachments?: string[];
  /** The repeating event this is an occurrence of. */
  seriesId?: string | null;
  /** False for an invitation: only its organizer can move or rename it. */
  canModify?: boolean;
  /** It has a video conference attached. */
  meet?: boolean;
  /** Where to join the meeting. */
  meetingLink?: string | null;
  /** Changed offline: not sent yet. */
  pending?: boolean;
  /** Its own color, one of eventColors.ts; none: the calendar's. */
  colorId?: string | null;
}

export interface Task {
  id: string;
  content: string;
  /** Local midnight of the due day; none: listed apart from the calendar. */
  due?: Date;
  /** Exact due time, when the task has one. */
  dueTime?: Date;
  /** How long it takes, if known. */
  durationMinutes?: number | null;
  completed: boolean;
  /** Todoist priority: 4 = highest, 1 = none. */
  priority: Priority;
  projectId?: string | null;
  description?: string | null;
  labels?: string[];
  /** The task this is a subtask of. */
  parentId?: string | null;
  recurring?: boolean;
  /** How it repeats, in Todoist's words ("every monday"). */
  dueString?: string | null;
  /** Its page on the web, for a pull request of GitHub. */
  link?: string | null;
  /** False for what Windar only reads, from GitHub. */
  canModify?: boolean;
  /** Changed offline: not sent yet. */
  pending?: boolean;
}

export type Recurrence = "daily" | "weekly" | "monthly" | "yearly";
export type Weekday = "MO" | "TU" | "WE" | "TH" | "FR" | "SA" | "SU";

/** How an event repeats (Repeat in models.py). */
export interface Repeat {
  freq: Recurrence;
  /** Every `interval` days, weeks... */
  interval: number;
  /** Weekly: on these days; empty = the day the event starts on. */
  days: Weekday[];
  /** Monthly: on the same weekday (the second Tuesday) instead of the same date. */
  onWeekday: boolean;
  /** yyyy-MM-dd, inclusive. */
  until: string | null;
  count: number | null;
}

/** The repetition of an event's series; `custom`: it repeats in a way the form cannot show. */
export interface SeriesInfo {
  repeat: Repeat | null;
  custom: boolean;
}

/** Which occurrences of a repeating event a change is for. */
export type Scope = "one" | "following" | "all";
export type Answer = "accepted" | "tentative" | "declined";

/** Notify this many minutes before the start; "default" = the calendar's own reminders. */
export type Alert = number | "default" | "none";

export interface NewEventInput {
  calendarId: string;
  title: string;
  location?: string;
  /**
   * Timed events: the wall-clock time in `timeZone`, held in a Date as if it were local time.
   * All-day events: local midnight of the first day.
   */
  start: Date;
  /** Exclusive, like `start`. */
  end: Date;
  allDay: boolean;
  /** IANA zone, e.g. "Europe/Vienna". */
  timeZone: string;
  /** Null = does not repeat. Left out when changing a series: as it was. */
  recurrence?: Repeat | null;
  /** Email addresses, without the user's own. Left out: as they are. */
  guests?: string[];
  /** Left out: as it is. */
  meet?: boolean;
  /** Google emails the guests about this. */
  notifyGuests?: boolean;
  alert: Alert;
  /** One of EVENT_COLORS, "" for its calendar's. Left out: as it is. */
  colorId?: string;
  notes?: string;
  /** Ids from DataSource.pickAttachments. */
  attachmentIds: string[];
}

export type Priority = 1 | 2 | 3 | 4;

export interface NewTaskInput {
  content: string;
  /** Local midnight of the due day. */
  due?: Date;
  /** Todoist: 1 = none, 4 = urgent. */
  priority: Priority;
  /** Undefined = Inbox. */
  projectId?: string;
  notes?: string;
  // When changing a task, what is left out below stays as it is.
  /** HH:mm; null = no time. */
  dueTime?: string | null;
  /** How many minutes it takes; null = not said. */
  durationMinutes?: number | null;
  /** In Todoist's words: "every day"; null = does not repeat. */
  repeat?: string | null;
  labels?: string[];
  parentId?: string;
}

/** A new event filled in beforehand, all but its day. */
export interface EventTemplate {
  /** "" for one that is not saved yet. */
  id: string;
  name: string;
  title: string;
  location: string;
  allDay: boolean;
  /** HH:mm; null = the time the form has. */
  startTime: string | null;
  /** How long it lasts. */
  minutes: number;
  calendarId: string;
  recurrence: Repeat | null;
  guests: string[];
  meet: boolean;
  alert: Alert;
  colorId: string;
  notes: string;
}

export interface Project {
  id: string;
  name: string;
  color: string;
  isInbox: boolean;
}

export interface Place {
  name: string;
  address: string;
}

export interface PickedFile {
  id: string;
  name: string;
  size: number;
}

export interface DateRange {
  start: Date;
  /** Exclusive. */
  end: Date;
}

export interface WidgetData {
  calendars: Calendar[];
  events: CalendarEvent[];
  /** Tasks with a due date. */
  tasks: Task[];
  /** Open tasks without one. */
  undated: Task[];
}

/** Found in the services themselves, beyond the days that are loaded. */
export interface SearchResult {
  events: CalendarEvent[];
  tasks: Task[];
  /** What could not be searched. */
  unavailable: string[];
}

export type ServiceState = "ok" | "needs_auth" | "needs_setup" | "error" | "disabled";

export interface SourceStatus {
  google: ServiceState;
  todoist: ServiceState;
  offline: boolean;
  updatedAt: Date | null;
  message: string | null;
  /** Changes made offline, waiting to be sent. */
  pending: number;
  /** Changes made offline that could not be saved in the end. */
  problems: string[];
}

/** A read-only calendar subscribed by iCal link. */
export interface CalendarLink {
  id: string;
  name: string;
  color: string;
  /** The guide it was added from. */
  service: LinkService;
}

/** Services Windar reads through an iCal link; "link" is any other one. */
export type LinkService = "outlook" | "icloud" | "moodle" | "link";
export type ServiceId = "google" | "todoist" | "github" | LinkService;

/** A calendar account Windar is signed in to, and can write to. */
export interface CalendarAccount {
  /** "google" for the first, then "google-2", "microsoft-1", "icloud-1"… */
  id: string;
  service: "google" | "microsoft" | "icloud";
  /** Its address; empty for a single Google account. */
  name: string;
  /** False: it needs a new sign-in. */
  connected: boolean;
}

export interface ConnectionStatus {
  /** `configured`: the user's own key is there. `oneClick`: Windar has one, so signing in needs no other. */
  google: { configured: boolean; connected: boolean; oneClick: boolean };
  microsoft: { oneClick: boolean };
  todoist: { connected: boolean; oneClick: boolean };
  /** `signedIn`: with Windar's app, not with a token. */
  github: { connected: boolean; oneClick: boolean; signedIn: boolean };
  links: CalendarLink[];
  accounts: CalendarAccount[];
}

export type WindowAction = "minimize" | "maximize" | "close";

/** Pages the service guides link to; the addresses are in bridge.py (HELP_PAGES). */
export type HelpTopic =
  | "google_personal"
  | "google_clients"
  | "google_calendar_api"
  | "google_drive_api"
  | "google_help"
  | "todoist_token"
  | "todoist_help"
  | "github_device"
  | "github_token"
  | "github_help"
  | "outlook_calendar"
  | "outlook_work"
  | "outlook_help"
  | "microsoft_apps"
  | "microsoft_azure"
  | "microsoft_help"
  | "apple_account"
  | "apple_passwords_help"
  | "icloud_calendar"
  | "icloud_help"
  | "moodle_help"
  | "google_calendar_settings"
  | "ical_help"
  | "claude_keys"
  | "open_meteo"
  | "weather_licence";

/** Something the widget can show or hide: a calendar, a Todoist project or section, a GitHub repository. */
export interface ShowOption {
  /** "google:<id>", "todoist:project:<id>", "todoist:section:<id>", "ics:<id>", "github:<repository>"
   * or "github-kind:<what>". */
  key: string;
  name: string;
  color: string | null;
  shown: boolean;
  /** Todoist: the project's sections. */
  children: ShowOption[];
  /** The account of a calendar (CalendarAccount.id). */
  account?: string | null;
}

/** Per service; null when it is not connected or could not be reached. */
export interface ShowOptions {
  /** Of every Google account. */
  google: ShowOption[] | null;
  todoist: ShowOption[] | null;
  links: ShowOption[];
  /** Calendars of the Outlook and iCloud accounts. */
  accounts: ShowOption[];
  /** The repositories chosen on GitHub, also those hidden for now. */
  github: ShowOption[] | null;
  /** What to show of them: milestones, reviews, releases. */
  githubKinds: ShowOption[] | null;
}

/** A rounded rectangle of the window shape, in physical pixels. */
export interface ShapeRect {
  x: number;
  y: number;
  w: number;
  h: number;
  r: number;
}

/** What Claude read in a photo (PhotoReading in models.py). Null = not in the photo. */
export interface PhotoReading {
  kind: "event" | "task";
  title: string;
  location: string | null;
  allDay: boolean;
  /** yyyy-MM-dd; a task's due day. */
  startDate: string | null;
  /** HH:mm */
  startTime: string | null;
  /** Inclusive. */
  endDate: string | null;
  endTime: string | null;
  recurrence: Recurrence | null;
  notes: string | null;
  /** The photo shows other events or tasks too. */
  moreItems: boolean;
}

export interface PickedPhoto {
  id: string;
  /** A small version, as a data: URL. */
  preview: string;
}

/** Fills in the new item form from a photo, with Claude. */
export interface PhotoSource {
  /** Whether a Claude API key is saved. */
  connected(): Promise<boolean>;
  /** Checks the key, then keeps it. */
  connect(apiKey: string): Promise<void>;
  disconnect(): Promise<void>;
  /** Opens the system file dialog; null if cancelled. */
  pick(): Promise<PickedPhoto | null>;
  read(photoId: string): Promise<PhotoReading>;
}

/** A city as Open-Meteo names it, for its weather. */
export interface City {
  name: string;
  region: string | null;
  country: string | null;
  latitude: number;
  longitude: number;
}

/** The hour that begins at `time`. */
export interface WeatherHour {
  time: Date;
  temperature: number;
  /** Of rain or snow, in percent; null = unknown. */
  rainChance: number | null;
  /** What the sky does, as a WMO code. */
  code: number;
}

export interface WeatherDay {
  day: Date;
  code: number;
  low: number;
  high: number;
  wind: number;
  /** Null where the sun does not set, or does not rise. */
  sunset: Date | null;
}

/** Degrees Celsius and km/h, in the days of this computer's time zone. */
export interface Forecast {
  fetchedAt: Date;
  temperature: number;
  feelsLike: number;
  code: number;
  isDay: boolean;
  wind: number;
  hours: WeatherHour[];
  /** From today on. */
  days: WeatherDay[];
}

export interface WeatherReport {
  /** Null: not chosen yet. */
  city: City | null;
  forecast: Forecast | null;
  /** The service did not answer: the forecast, if any, is the last known one. */
  offline: boolean;
}

/** Every option of the Settings page, wherever Windar keeps it. */
export interface Settings {
  /** "system": the same as Windows. */
  theme: "light" | "system" | "dark";
  /** Restart the taskbar when a theme is chosen: it keeps the old icon otherwise. */
  refreshTaskbar: boolean;
  /** Windar's red and blue, or the color chosen in Windows. */
  accent: "windar" | "windows";
  language: "system" | Language;
  weekStart: "system" | WeekStart;
  timeFormat: "system" | "12h" | "24h";
  /** The order of day, month and year. */
  dateFormat: "system" | "dmy" | "mdy" | "ymd";
  /** The keys of the shortcuts that do not have their usual ones: { "new-event": "Ctrl+Alt+E" }. */
  shortcuts: Record<string, string>;
  /** The shortcuts that are off. */
  shortcutsOff: string[];
  /** What the main window shows when Windar starts. */
  openingView: "day" | "three" | "workweek" | "week" | "month" | "year" | "agenda";
  /** The number of each week beside the Month view. */
  weekNumbers: boolean;
  /** IANA zone whose hours are beside the local ones; empty = none. */
  secondTimeZone: string;
  /** The main window's top bar; a smaller one is used while the window has no room for it. */
  topBar: "full" | "standard" | "narrow";
  /** Id of the calendar for new events; empty = the first one that can be changed. */
  defaultCalendar: string;
  /** For events without a reminder; 0 = when they start. */
  defaultAlertMinutes: number;
  refreshMinutes: number;
  /** Size of the widget: 1 = 100%. */
  zoom: number;
  /** The widget slides away at the screen's edge. */
  edgeHide: boolean;
  /** Start with Windows. */
  autostart: boolean;
  /** What "system" stands for. Not a setting of Windar's. */
  windows: WindowsInfo;
}

export type Language = "en" | "it";
export type WeekStart = "monday" | "sunday" | "saturday";

/** What the user chose in Windows. */
export interface WindowsInfo {
  language: Language;
  /** In Windows' notation: "dd/MM/yyyy". */
  shortDate: string;
  hour24: boolean;
  weekStart: WeekStart;
  /** The accent color for light backgrounds, "#rrggbb", and for dark ones. */
  accentLight: string | null;
  accentDark: string | null;
}

/** An event of an .ics file, not in any calendar yet. */
export type FileEvent = Pick<CalendarEvent, "title" | "start" | "end" | "allDay" | "location"> & {
  repeats: boolean;
};

/** An .ics file that Windar was asked to open. */
export interface CalendarFile {
  id: string;
  name: string;
  events: FileEvent[];
  /** Events that could not be read. */
  skipped: number;
}

/** What the tray icon, the jump list, a global shortcut or a file asks of the main window. */
export type AppCommand = "new-event" | "new-task" | "today" | "search" | "import";

/** A form the widget opens in the main window; a new task without a day has no date. */
export type AppForm =
  | { action: "new-event"; day: Date }
  | { action: "new-task"; day?: Date }
  | { action: "edit-task"; id: string };

/** What the page of the main window is told to do; the widget's forms say more. */
export interface CommandDetail {
  action: AppCommand | "edit-task";
  /** yyyy-MM-dd */
  day?: string;
  undated?: boolean;
  /** The task to edit. */
  id?: string;
}

/** Where the widget reads and writes data: mock in the browser, Python bridge in the app. */
export interface DataSource {
  load(range: DateRange, force?: boolean): Promise<WidgetData & { status?: SourceStatus }>;
  setTaskCompleted(taskId: string, completed: boolean): Promise<void>;
  createEvent(input: NewEventInput): Promise<CalendarEvent>;
  createTask(input: NewTaskInput): Promise<Task>;
  /**
   * Change an event, `original` being the event as the form was opened on it: only the differences are
   * saved, and refused if they clash with a change made elsewhere. Its attachments stay as they are.
   */
  updateEvent(original: CalendarEvent, input: NewEventInput, scope: Scope): Promise<CalendarEvent>;
  /** `notify`: Google emails the guests that it is cancelled. */
  deleteEvent(eventId: string, scope: Scope, notify: boolean): Promise<void>;
  /** Answer an invitation. */
  answerEvent(eventId: string, answer: Answer, scope: Scope): Promise<void>;
  eventSeries(eventId: string): Promise<SeriesInfo>;
  /** Like updateEvent. */
  updateTask(original: Task, input: NewTaskInput): Promise<Task>;
  deleteTask(taskId: string): Promise<void>;
  /** Takes back the last change; what it was, or null when there is nothing to undo. */
  undo(): Promise<string | null>;
  redo(): Promise<string | null>;
  /** The user has read which offline changes were not saved. */
  clearProblems(): Promise<void>;
  /** Events and tasks of any time, by title, place and notes. */
  search(query: string): Promise<SearchResult>;
  todoistLabels(): Promise<string[]>;
  todoistProjects(): Promise<Project[]>;
  searchPlaces(query: string): Promise<Place[]>;
  /** Asks the service only when what is known is old. `retry`: also when it has just failed. */
  weather(retry?: boolean): Promise<WeatherReport>;
  searchCities(query: string): Promise<City[]>;
  /** One of those found; null: no weather. */
  setWeatherCity(city: City | null): Promise<void>;
  /** When these people are busy; null for the ones who do not share it. */
  busyTimes(emails: string[], range: DateRange): Promise<Record<string, DateRange[] | null>>;
  templates(): Promise<EventTemplate[]>;
  /** Adds it, or replaces the one with its name. Like deleteTemplate, returns all of them. */
  saveTemplate(template: EventTemplate): Promise<EventTemplate[]>;
  deleteTemplate(id: string): Promise<EventTemplate[]>;
  /** Saves the events of these calendars as an .ics file: how many, or null if cancelled. */
  exportEvents(range: DateRange, calendarIds: string[], name: string): Promise<number | null>;
  /** One event as an .ics file; false if cancelled. */
  exportEvent(event: CalendarEvent): Promise<boolean>;
  /** Opens the system file dialog. */
  pickAttachments(): Promise<PickedFile[]>;
  photos: PhotoSource;
  connectionStatus(): Promise<ConnectionStatus>;
  /** What each connected service holds, and whether the widget shows it. */
  showOptions(): Promise<ShowOptions>;
  setShown(key: string, shown: boolean): Promise<void>;
  /** Several at once, with one reload. */
  setAllShown(keys: string[], shown: boolean): Promise<void>;
  /** As if they had never been turned on or off: a repository is no longer one of the chosen. */
  forgetShown(keys: string[]): Promise<void>;
  /** Opens a file dialog for the OAuth client file; false if cancelled. */
  chooseGoogleClientFile(another: boolean): Promise<boolean>;
  /** Opens the browser for Google consent; resolves once signed in. `another`: beside those connected.
   * `oneClick`: with Windar's key, not with the user's own. */
  connectGoogle(another: boolean, oneClick: boolean): Promise<void>;
  /** Opens the browser too. `clientId`: of the app the user registered with Microsoft; empty for Windar's. */
  connectMicrosoft(clientId: string): Promise<void>;
  /** `password`: an app-specific one. */
  connectICloud(appleId: string, password: string): Promise<void>;
  /** When a sign-in has ended (Google and Microsoft). */
  signInAgain(accountId: string): Promise<void>;
  disconnectAccount(accountId: string): Promise<void>;
  /** `token`: the user's API token; empty to sign in in the browser, with Windar's key. */
  connectTodoist(token: string): Promise<void>;
  disconnectTodoist(): Promise<void>;
  /** Also with a new token: the chosen repositories stay. */
  connectGitHub(token: string): Promise<void>;
  /** The code to type on GitHub's page (the help topic "github_device"). */
  startGitHubSignIn(): Promise<string>;
  /** Resolves once the user has typed it. */
  finishGitHubSignIn(): Promise<void>;
  /** Opens GitHub's page to choose what Windar's app can see. */
  chooseGitHubRepositories(): Promise<void>;
  disconnectGitHub(): Promise<void>;
  /** Every repository to choose from, and whether each is shown. */
  githubRepositories(): Promise<ShowOption[]>;
  addCalendarLink(name: string, url: string, color: string, service: LinkService): Promise<CalendarLink>;
  removeCalendarLink(id: string): Promise<void>;
  openHelp(topic: HelpTopic): Promise<void>;
  /** The .ics file Windar was opened with, or null. */
  readCalendarFile(): Promise<CalendarFile | null>;
  /** Adds the events at these places in the file: the ones added, and why it stopped if it did. */
  importEvents(
    fileId: string,
    calendarId: string,
    chosen: number[],
  ): Promise<{ added: number[]; problem: string | null }>;
  settings(): Promise<Settings>;
  /** Saves these and uses them at once. Returns all of them. */
  changeSettings(changes: Partial<Settings>): Promise<Settings>;
  /** Shows one of Windar's folders in Explorer. */
  openFolder(name: "settings" | "logs"): Promise<void>;
  /** Only in the desktop app. */
  setShape?(rects: ShapeRect[]): Promise<void>;
  /** Desktop app: the widget window's new size in logical pixels. */
  resizeWidget?(width: number, height: number): Promise<void>;
  /** Desktop app: bring up the main Windar window. */
  openMainWindow?(day?: Date): Promise<void>;
  /** Desktop app: bring up the main window with a form. */
  openForm?(form: AppForm): Promise<void>;
  /** Desktop app: the floating details window of an event or task, `top` px below the widget's top. */
  openDetails?(kind: "event" | "task", id: string, day: Date, top: number): Promise<void>;
  /** Close the floating window this page is in. */
  closeWindow?(): Promise<void>;
  /** Popups only: make the floating window this page is in taller (logical pixels). */
  growWindow?(height: number): Promise<void>;
  /** Main window: its own title-bar buttons. */
  windowControl?(action: WindowAction): Promise<void>;
  /** Main window: where the Maximize button is, for the Snap layouts of Windows. */
  placeMaximizeButton?(left: number, top: number, right: number, bottom: number): Promise<void>;
  /** Opens a page in the default browser (only Google Calendar events, GitHub and known meeting services). */
  openLink?(url: string): Promise<void>;
}
