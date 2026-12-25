import { addDays, addMinutes, addYears, format, parse, startOfDay } from "date-fns";
import { search } from "./calendarView";
import { daysInRange } from "./dates";
import { every, weekdayOf } from "./eventDraft";
import { repeatDays } from "./mockSeries";
import { mockCities, mockForecast } from "./mockWeather";
import { DEFAULT_SETTINGS } from "./prefs.svelte";
import type {
  Answer,
  Calendar,
  CalendarAccount,
  CalendarEvent,
  CalendarFile,
  CalendarLink,
  City,
  ConnectionStatus,
  DataSource,
  DateRange,
  EventTemplate,
  LinkService,
  NewEventInput,
  NewTaskInput,
  PhotoReading,
  PhotoSource,
  PickedFile,
  Place,
  Project,
  Repeat,
  Scope,
  SearchResult,
  SeriesInfo,
  Settings,
  ShowOption,
  ShowOptions,
  SourceStatus,
  Task,
  WeatherReport,
  WidgetData,
} from "./types";

const PROJECTS: Project[] = [
  { id: "inbox", name: "Inbox", color: "#DC4C3E", isInbox: true },
  { id: "uni", name: "University", color: "#4180FF", isInbox: false },
  { id: "home", name: "Home", color: "#369307", isInbox: false },
];

const REPOSITORIES = [
  { name: "anna/windar", color: "#8250df" },
  { name: "anna/thesis", color: "#1a7f37" },
  { name: "photo-club/website", color: "#0969da" },
];
const GITHUB_KINDS = [
  { key: "github-kind:milestones", name: "Milestones with a due date" },
  { key: "github-kind:reviews", name: "Pull requests waiting for your review" },
  { key: "github-kind:releases", name: "Published releases" },
];

/** Fake data for developing the UI in a browser, before the Python backend exists. */

const CALENDARS: Calendar[] = [
  { id: "uni", name: "University", color: "#34c76f", canWrite: true },
  { id: "photo", name: "Photography", color: "#8fd4d2", canWrite: true },
  { id: "club", name: "Club", color: "#a9d46b", canWrite: true },
  { id: "concerts", name: "Concerts", color: "#2747b8", canWrite: false },
  { id: "personal", name: "Personal", color: "#ff453a", canWrite: true },
  { id: "deadlines", name: "Deadlines", color: "#ffd60a", canWrite: true },
];

function at(day: Date, hours: number, minutes = 0): Date {
  return addMinutes(startOfDay(day), hours * 60 + minutes);
}

/** Small deterministic PRNG so the fake month looks the same on every reload. */
function seeded(seed: number): () => number {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 2 ** 32;
  };
}

function buildEvents(range: DateRange): CalendarEvent[] {
  const events: CalendarEvent[] = [];
  // Ids stay the same whatever range is loaded, as the real calendars' do.
  const add = (e: Omit<CalendarEvent, "id" | "responseStatus"> & Partial<CalendarEvent>) =>
    events.push({
      id: `evt-${e.calendarId}-${e.start.toISOString()}-${e.title}`,
      responseStatus: "accepted",
      seriesId: e.recurring ? `${e.calendarId}|${e.title}` : null,
      ...e,
    });

  for (const day of daysInRange(range.start, range.end)) {
    const dow = day.getDay();
    const rand = seeded(day.getFullYear() * 400 + day.getMonth() * 32 + day.getDate());
    if (dow === 2 || dow === 5) {
      add({
        calendarId: "uni",
        title: "Art History — Lecture",
        location: "Room 12",
        start: at(day, 10),
        end: at(day, 12),
        allDay: false,
        recurring: true,
        reminders: [10],
        ownReminders: true,
        description: "Chapter 7: light and color. Bring a notebook.",
        attachments: ["slides-ch7.pdf"],
      });
    }
    if (dow === 3) {
      add({
        calendarId: "uni",
        title: "Drawing & Composition — Workshop",
        location: "Room 30",
        start: at(day, 14),
        end: at(day, 16),
        allDay: false,
        meet: true,
        meetingLink: "https://meet.google.com/abc-defg-hij",
      });
    }
    if (dow === 1 || dow === 4) {
      for (const calendarId of ["photo", "club"]) {
        add({
          calendarId,
          title: "Photography class",
          location: "Studio 5, 12 Example Street, Sampletown",
          start: at(day, 17),
          end: at(day, 19),
          allDay: false,
          recurring: true,
          reminders: [30],
          attendees: [
            {
              name: "Teacher",
              email: "teacher@example.com",
              responseStatus: "accepted",
              organizer: true,
            },
            { name: "You", email: "me@example.com", responseStatus: "accepted", organizer: false, me: true },
            { name: "Guest One", email: "one@example.com", responseStatus: "tentative", organizer: false },
            { name: "Guest Two", email: "two@example.com", responseStatus: "needsAction", organizer: false },
          ],
          canModify: calendarId === "club",
        });
      }
    }
    if (dow === 6 && rand() < 0.6) {
      add({
        calendarId: "photo",
        title: "Photo walk",
        location: "Old Harbor, Sampletown",
        start: at(day, 14),
        end: at(day, 16, 30),
        allDay: false,
      });
    }
    if ((dow === 1 || dow === 5) && rand() < 0.7) {
      add({
        calendarId: "personal",
        title: "Evening walk",
        start: at(day, 18),
        end: at(day, 19, 30),
        allDay: false,
      });
    }
    if (rand() < 0.08) {
      add({
        calendarId: "deadlines",
        title: "Assignment due",
        start: startOfDay(day),
        end: addDays(startOfDay(day), 1),
        allDay: true,
      });
    }
    if (day.getMonth() === 11 && day.getDate() === 9) {
      add({
        calendarId: "concerts",
        title: "The Example Orchestra | Winter Season | Concert 6 – Symphonies of the North",
        location: "Grand Hall, Sampletown",
        start: at(day, 21),
        end: at(day, 23),
        allDay: false,
        responseStatus: "needsAction",
      });
    }
    if (day.getMonth() === 11 && (day.getDate() === 25 || day.getDate() === 26)) {
      add({
        calendarId: "personal",
        title: day.getDate() === 25 ? "Christmas Day" : "St. Stephen's Day",
        start: startOfDay(day),
        end: addDays(startOfDay(day), 1),
        allDay: true,
      });
    }
  }
  add({
    calendarId: "personal",
    title: "Weekend trip — Lakeside",
    location: "Lakeside, Sampleland",
    start: at(new Date(2026, 11, 27), 8),
    end: at(new Date(2026, 11, 29), 18),
    allDay: false,
  });
  return events;
}

function buildTasks(today: Date): Task[] {
  const t0 = startOfDay(today);
  return [
    {
      id: "task-1",
      content: "!!! Renew the library card",
      due: new Date(2026, 11, 9),
      completed: true,
      priority: 4,
    },
    {
      id: "task-2",
      content: "Submit essay 3",
      due: t0,
      completed: false,
      priority: 4,
      projectId: "uni",
      description: "Upload the essay and its sources.",
      labels: ["university", "writing"],
    },
    {
      id: "task-3",
      content: "Call the bike shop",
      due: t0,
      dueTime: at(t0, 17),
      completed: false,
      priority: 2,
    },
    {
      id: "task-4",
      content: "Pay the course fee",
      due: addDays(t0, -2),
      completed: false,
      priority: 3,
    },
    { id: "task-5", content: "Buy Christmas gifts", due: addDays(t0, 3), completed: false, priority: 1 },
    { id: "task-6", content: "Prepare exam summary", due: addDays(t0, 6), completed: false, priority: 3 },
    { id: "task-7", content: "Read chapter 7", completed: false, priority: 1, parentId: "task-6" },
    { id: "task-8", content: "Redo last year's exam", completed: true, priority: 1, parentId: "task-6" },
    {
      id: "task-9",
      content: "Water the plants",
      due: addDays(t0, 1),
      completed: false,
      priority: 1,
      projectId: "home",
      recurring: true,
      dueString: "every 3 days",
    },
    { id: "task-10", content: "Sort holiday photos", completed: false, priority: 1, projectId: "home" },
    { id: "task-11", content: "Find a new backpack", completed: false, priority: 2 },
  ];
}

/** Done long ago: only the search finds them. */
const ARCHIVED_TASKS: Task[] = [
  { id: "old-1", content: "Hand in first draft", due: new Date(2023, 4, 12), completed: true, priority: 3 },
];

const POSTER = `<svg xmlns="http://www.w3.org/2000/svg" width="180" height="240">
<rect width="180" height="240" fill="#f4b740"/><circle cx="90" cy="95" r="52" fill="#d1495b"/>
<text x="90" y="190" font-family="sans-serif" font-size="25" font-weight="bold" text-anchor="middle">JAZZ NIGHT</text>
<text x="90" y="215" font-family="sans-serif" font-size="14" text-anchor="middle">20:00 Blue Room</text></svg>`;

function mockReadings(today: Date): (PhotoReading | null)[] {
  const nothing = { location: null, allDay: false, startTime: null, endDate: null, endTime: null };
  const inDays = (n: number) => format(addDays(today, n), "yyyy-MM-dd");
  return [
    {
      ...nothing,
      kind: "event",
      title: "Jazz Night: The Example Quartet",
      location: "Blue Room, 7 Example Street, Sampletown",
      startDate: inDays(9),
      startTime: "20:00",
      endTime: "23:30",
      recurrence: null,
      notes: "Tickets 18 €, students 10 €\nDoors open at 19:30",
      moreItems: true,
    },
    {
      ...nothing,
      kind: "task",
      title: "Return the library books",
      startDate: inDays(4),
      startTime: "18:00",
      recurrence: null,
      notes: "Three books, bring the card",
      moreItems: false,
    },
    null,
  ];
}

/** A repeating event: the first one, and how it repeats. */
interface Series {
  first: CalendarEvent;
  repeat: Repeat;
}

/** Everything the user can change, so that Undo is going back to the copy made before. */
interface Data {
  created: CalendarEvent[];
  series: Series[];
  /** Changes made to single events: deleted ids, and edited versions by id. */
  removed: Set<string>;
  changed: Map<string, CalendarEvent>;
  /** Series that stop at this time. */
  ended: Map<string, number>;
  tasks: Task[];
}

const DAY_MS = 24 * 60 * 60 * 1000;
/** How the built events repeat, by title. */
const BUILT_REPEATS: Record<string, Repeat> = {
  "Art History — Lecture": { ...every("weekly"), days: ["TU", "FR"] },
  "Photography class": { ...every("weekly"), days: ["MO", "TH"] },
};

export class MockSource implements DataSource {
  private data: Data;
  private past: { label: string; data: Data }[] = [];
  private future: { label: string; data: Data }[] = [];
  private ids = 0;

  constructor(today: Date = new Date()) {
    this.data = {
      created: [],
      series: [],
      removed: new Set(),
      changed: new Map(),
      ended: new Map(),
      tasks: buildTasks(today),
    };
  }

  private occurrences({ first, repeat }: Series, range: DateRange): CalendarEvent[] {
    const time = first.start.getTime() - startOfDay(first.start).getTime();
    const length = first.end.getTime() - first.start.getTime();
    return repeatDays(repeat, first.start, range).map((day) => {
      const start = new Date(day.getTime() + time);
      return {
        ...first,
        id: `${first.id}@${start.toISOString()}`,
        start,
        end: new Date(start.getTime() + length),
      };
    });
  }

  private events(range: DateRange): CalendarEvent[] {
    const { created, series, removed, changed, ended } = this.data;
    return [...buildEvents(range), ...created, ...series.flatMap((s) => this.occurrences(s, range))]
      .filter((e) => !removed.has(e.id) && e.start.getTime() < (ended.get(e.seriesId ?? "") ?? Infinity))
      .map((e) => changed.get(e.id) ?? e)
      .filter((e) => e.start < range.end && e.end > range.start && e.responseStatus !== "declined");
  }

  async load(range: DateRange): Promise<WidgetData & { status: SourceStatus }> {
    const tasks = this.data.tasks
      .filter((t) => !this.hidden.has(`todoist:project:${t.projectId}`))
      .map((t) => ({ ...t }));
    const github = this.github(range);
    return {
      calendars: [
        ...CALENDARS,
        ...this.connections.accounts
          .filter((a) => a.id !== "google")
          .map((a) => ({ id: `${a.id}:c`, name: a.name, color: "#33bab1", canWrite: true })),
      ]
        .filter((c) => !this.hidden.has(`google:${c.id}`))
        .concat(github.calendars),
      events: this.events(range)
        .filter((e) => !this.hidden.has(`google:${e.calendarId}`))
        .concat(github.events),
      tasks: tasks.filter((t) => t.due),
      undated: tasks.filter((t) => !t.due && !t.completed).concat(github.undated),
      status: {
        google: "ok",
        todoist: "ok",
        offline: false,
        updatedAt: new Date(),
        message: null,
        pending: 0,
        problems: [],
      },
    };
  }

  /** Before a change: keep a copy to come back to. */
  private remember(label: string): void {
    this.past.push({ label, data: structuredClone(this.data) });
    this.future = [];
  }

  private step(from: "past" | "future", to: "past" | "future"): string | null {
    const last = this[from].pop();
    if (!last) return null;
    this[to].push({ label: last.label, data: this.data });
    this.data = last.data;
    return last.label;
  }

  async undo(): Promise<string | null> {
    return this.step("past", "future");
  }

  async redo(): Promise<string | null> {
    return this.step("future", "past");
  }

  async clearProblems(): Promise<void> {}

  private task(taskId: string): Task {
    const task = this.data.tasks.find((t) => t.id === taskId);
    if (!task) throw new Error(`Unknown task ${taskId}`);
    return task;
  }

  async setTaskCompleted(taskId: string, completed: boolean): Promise<void> {
    const { content } = this.task(taskId);
    this.remember(`${completed ? "Complete" : "Reopen"} “${content}”`);
    this.task(taskId).completed = completed;
  }

  /** `known`: the event as it was, when changing one. */
  private toEvent(id: string, input: NewEventInput, known?: CalendarEvent): CalendarEvent {
    const me = { name: "You", responseStatus: "accepted" as const, organizer: true, me: true };
    const guests = input.guests?.map((email) => ({
      name: email,
      email,
      organizer: false,
      responseStatus: "needsAction" as const,
    }));
    const meet = input.meet ?? known?.meet ?? false;
    return {
      ...(known ?? { responseStatus: "accepted" as const }),
      id,
      calendarId: input.calendarId,
      title: input.title,
      location: input.location,
      start: input.start,
      end: input.end,
      allDay: input.allDay,
      description: input.notes ?? null,
      reminders: typeof input.alert === "number" ? [input.alert] : [],
      ownReminders: input.alert !== "default",
      attendees: guests ? (guests.length ? [me, ...guests] : []) : known?.attendees,
      meet,
      meetingLink: meet ? "https://meet.google.com/abc-defg-hij" : null,
      colorId: input.colorId === undefined ? known?.colorId : input.colorId || null,
    };
  }

  private addSeries(input: NewEventInput, repeat: Repeat, known?: CalendarEvent): CalendarEvent {
    const id = `series-${++this.ids}`;
    const first = { ...this.toEvent(id, input, known), recurring: true, seriesId: id };
    this.data.series.push({ first, repeat });
    return first;
  }

  async createEvent(input: NewEventInput): Promise<CalendarEvent> {
    this.remember(`Create “${input.title}”`);
    if (input.recurrence) return this.addSeries(input, input.recurrence);
    const event = this.toEvent(`new-${++this.ids}`, input);
    this.data.created.push(event);
    return event;
  }

  async updateEvent({ id }: CalendarEvent, input: NewEventInput, scope: Scope): Promise<CalendarEvent> {
    const original = this.find(id);
    this.remember(`Change “${original.title}”`);
    const { data } = this;
    if (scope === "one" || !original.seriesId) {
      if (input.recurrence) {
        data.removed.add(original.id);
        return this.addSeries(input, input.recurrence, original);
      }
      const event = this.toEvent(original.id, input, original);
      data.changed.set(original.id, event);
      return event;
    }
    const seriesId = original.seriesId;
    const old = data.series.find((s) => s.first.id === seriesId);
    let { start, end } = input;
    let repeat = input.recurrence;
    if (repeat === undefined) {
      const { days, ...rest } = this.seriesOf(original).repeat ?? every("weekly");
      const from = weekdayOf(original.start);
      repeat = { ...rest, days: days.map((d) => (d === from ? weekdayOf(start) : d)) };
    }
    if (scope === "all") {
      // The same change, from the first occurrence on (a year ago for the built ones).
      const back = old ? original.start.getTime() - old.first.start.getTime() : 364 * DAY_MS;
      const days = Math.round(back / DAY_MS);
      start = addDays(start, -days);
      end = addDays(end, -days);
    }
    data.ended.set(seriesId, scope === "all" ? 0 : original.start.getTime());
    if (repeat) return this.addSeries({ ...input, start, end }, repeat, original);
    const event = {
      ...this.toEvent(`new-${++this.ids}`, { ...input, start, end }, original),
      recurring: false,
      seriesId: null,
    };
    data.created.push(event);
    return event;
  }

  private find(eventId: string): CalendarEvent {
    const now = new Date();
    const wide = { start: addDays(now, -800), end: addDays(now, 800) };
    const event = this.events(wide).find((e) => e.id === eventId);
    if (!event) throw new Error("This event is no longer available");
    return event;
  }

  async deleteEvent(eventId: string, scope: Scope): Promise<void> {
    const event = this.find(eventId);
    this.remember(`Delete “${event.title}”`);
    if (scope === "one" || !event.seriesId) this.data.removed.add(eventId);
    else this.data.ended.set(event.seriesId, scope === "all" ? 0 : event.start.getTime());
  }

  async answerEvent(eventId: string, answer: Answer): Promise<void> {
    const event = this.find(eventId);
    this.remember(`Answer “${event.title}”`);
    this.data.changed.set(eventId, {
      ...event,
      responseStatus: answer,
      attendees: event.attendees?.map((a) => (a.me ? { ...a, responseStatus: answer } : a)),
    });
  }

  private seriesOf(event: CalendarEvent): SeriesInfo {
    const own = this.data.series.find((s) => s.first.id === event.seriesId);
    return { repeat: own?.repeat ?? BUILT_REPEATS[event.title] ?? null, custom: false };
  }

  async eventSeries(eventId: string): Promise<SeriesInfo> {
    return this.seriesOf(this.find(eventId));
  }

  /** Put what the form says into a task. */
  private fill(task: Task, input: NewTaskInput): Task {
    const time = input.dueTime === undefined && task.dueTime ? format(task.dueTime, "HH:mm") : input.dueTime;
    const repeat = input.repeat === undefined ? task.dueString : input.repeat;
    return Object.assign(task, {
      content: input.content,
      due: input.due,
      dueTime: input.due && time ? parse(time, "HH:mm", input.due) : undefined,
      durationMinutes: input.durationMinutes === undefined ? task.durationMinutes : input.durationMinutes,
      priority: input.priority,
      projectId: input.projectId ?? task.projectId,
      description: input.notes ?? null,
      labels: input.labels ?? task.labels,
      parentId: input.parentId ?? task.parentId,
      dueString: repeat ?? null,
      recurring: Boolean(repeat),
    });
  }

  async createTask(input: NewTaskInput): Promise<Task> {
    this.remember(`Create “${input.content}”`);
    const empty: Task = { id: `task-new-${++this.ids}`, content: "", completed: false, priority: 1 };
    const task = this.fill(empty, input);
    this.data.tasks.push(task);
    return { ...task };
  }

  async updateTask({ id, content }: Task, input: NewTaskInput): Promise<Task> {
    this.remember(`Change “${content}”`);
    return { ...this.fill(this.task(id), input) };
  }

  async deleteTask(taskId: string): Promise<void> {
    this.remember(`Delete “${this.task(taskId).content}”`);
    this.data.tasks = this.data.tasks.filter((t) => t.id !== taskId && t.parentId !== taskId);
  }

  async search(query: string): Promise<SearchResult> {
    await new Promise((r) => setTimeout(r, 300));
    const now = new Date();
    const events = this.events({ start: addYears(now, -6), end: addYears(now, 6) });
    const all = [...this.data.tasks, ...ARCHIVED_TASKS];
    const ids = new Set(search(events, all, query, 200).map((hit) => hit.id));
    return {
      events: events.filter((e) => ids.has(e.id)),
      tasks: all.filter((t) => ids.has(t.id)),
      unavailable: [],
    };
  }

  async todoistLabels(): Promise<string[]> {
    return ["errand", "university", "writing"];
  }

  async todoistProjects(): Promise<Project[]> {
    return PROJECTS;
  }

  async searchPlaces(query: string): Promise<Place[]> {
    const q = query.trim();
    if (!q) return [];
    return [
      { name: q, address: `${q}, Sampletown` },
      { name: `${q} Station`, address: `${q} Station, Sampletown` },
    ];
  }

  private city: City | null = mockCities("Salzburg")[0];

  /** A city with "offline" in its name never answers. */
  async weather(): Promise<WeatherReport> {
    const { city } = this;
    const offline = city?.name.includes("offline") ?? false;
    return { city, forecast: city && mockForecast(new Date(), offline), offline };
  }

  async searchCities(query: string): Promise<City[]> {
    await new Promise((r) => setTimeout(r, 200));
    return mockCities(query.trim());
  }

  async setWeatherCity(city: City | null): Promise<void> {
    this.city = city;
  }

  private picked = 0;
  private linksAdded = 0;
  private connections: ConnectionStatus = {
    google: { configured: false, connected: false, oneClick: true },
    microsoft: { oneClick: true },
    todoist: { connected: true, oneClick: true },
    github: { connected: false, oneClick: true, signedIn: false },
    links: [],
    accounts: [],
  };

  async connectionStatus(): Promise<ConnectionStatus> {
    return structuredClone(this.connections);
  }

  private addAccount(service: CalendarAccount["service"], name: string): void {
    const { accounts } = this.connections;
    const number = accounts.filter((a) => a.service === service).length + 1;
    const first = service === "google" && number === 1;
    accounts.push({ id: first ? "google" : `${service}-${number}`, service, name, connected: true });
  }

  private hidden = new Set<string>(["google:concerts", "github-kind:releases"]);
  /** The repositories ticked, and whether each is shown. */
  private repositories = new Map<string, boolean>();

  private repository = (key: string): ShowOption => {
    const { name, color } = REPOSITORIES.find((r) => key === `github:${r.name}`) ?? REPOSITORIES[0];
    return { key, name, color, shown: this.repositories.get(key) ?? false, children: [] };
  };

  private github(range: DateRange): Pick<WidgetData, "calendars" | "events" | "undated"> {
    const shown = [...this.repositories.keys()].map(this.repository).filter((r) => r.shown);
    const due = addDays(startOfDay(new Date()), 2);
    const milestones = this.hidden.has("github-kind:milestones") || due < range.start || due >= range.end;
    const reviews = this.hidden.has("github-kind:reviews");
    return {
      calendars: shown.map((r) => ({ id: r.key, name: r.name, color: r.color ?? "", canWrite: false })),
      events: (milestones ? [] : shown).map((r) => ({
        id: `${r.key}:milestone:1`,
        calendarId: r.key,
        title: "Version 1.0",
        start: due,
        end: addDays(due, 1),
        allDay: true,
        responseStatus: "accepted",
        canModify: false,
        link: `https://github.com/${r.name}/milestone/1`,
        description: "Everything for the first release.",
      })),
      undated: (reviews ? [] : shown).map((r) => ({
        id: `${r.key}:pull:7`,
        content: "Make the installer smaller",
        completed: false,
        priority: 1,
        projectId: r.key,
        canModify: false,
        link: `https://github.com/${r.name}/pull/7`,
      })),
    };
  }

  async showOptions(): Promise<ShowOptions> {
    const option = (
      key: string,
      name: string,
      color: string | null,
      children: ShowOption[] = [],
      account: string | null = null,
    ) => ({
      key,
      name,
      color,
      shown: !this.hidden.has(key),
      children,
      account,
    });
    const google = this.connections.accounts.filter((a) => a.service === "google");
    const others = this.connections.accounts.filter((a) => a.service !== "google");
    const sections: Record<string, string[]> = { uni: ["Lectures", "Exams"], home: ["Errands"] };
    return {
      google: google.length
        ? google.flatMap((a) =>
            a.id === "google"
              ? CALENDARS.map((c) => option(`google:${c.id}`, c.name, c.color, [], a.id))
              : [option(`google:${a.id}:c`, "Projects", "#16a765", [], a.id)],
          )
        : null,
      accounts: others.map((a) => option(`google:${a.id}:c`, "Calendar", "#33bab1", [], a.id)),
      todoist: this.connections.todoist.connected
        ? PROJECTS.map((p) =>
            option(
              `todoist:project:${p.id}`,
              p.name,
              p.color,
              (sections[p.id] ?? []).map((name, i) => option(`todoist:section:${p.id}-${i}`, name, null)),
            ),
          )
        : null,
      links: this.connections.links.map((l) => option(`ics:${l.id}`, l.name, l.color)),
      github: this.connections.github.connected ? [...this.repositories.keys()].map(this.repository) : null,
      githubKinds: this.connections.github.connected
        ? GITHUB_KINDS.map((k) => option(k.key, k.name, null))
        : null,
    };
  }

  async setShown(key: string, shown: boolean): Promise<void> {
    if (key.startsWith("github:")) this.repositories.set(key, shown);
    else if (shown) this.hidden.delete(key);
    else this.hidden.add(key);
  }

  async setAllShown(keys: string[], shown: boolean): Promise<void> {
    for (const key of keys) await this.setShown(key, shown);
  }

  async forgetShown(keys: string[]): Promise<void> {
    for (const key of keys) {
      this.hidden.delete(key);
      this.repositories.delete(key);
    }
  }

  async connectGitHub(token: string): Promise<void> {
    if (token.trim().length < 10) throw new Error("GitHub did not accept this token");
    this.connections.github.connected = true;
    this.connections.github.signedIn = false;
  }

  async startGitHubSignIn(): Promise<string> {
    return "WDJB-MJHT";
  }

  async finishGitHubSignIn(): Promise<void> {
    await new Promise((r) => setTimeout(r, 4000));
    this.connections.github.connected = true;
    this.connections.github.signedIn = true;
  }

  async chooseGitHubRepositories(): Promise<void> {}

  async disconnectGitHub(): Promise<void> {
    this.connections.github.connected = false;
    this.repositories.clear();
  }

  async githubRepositories(): Promise<ShowOption[]> {
    return REPOSITORIES.map((r) => this.repository(`github:${r.name}`));
  }

  async chooseGoogleClientFile(): Promise<boolean> {
    this.connections.google.configured = true;
    return true;
  }

  async connectGoogle(another: boolean): Promise<void> {
    await new Promise((r) => setTimeout(r, 800)); // the browser sign-in
    this.connections.google.connected = true;
    this.addAccount("google", another ? "work@example.com" : "me@example.com");
  }

  async connectMicrosoft(clientId: string): Promise<void> {
    if (clientId && !/^[0-9a-f-]{36}$/i.test(clientId.trim()))
      throw new Error("This is not an application ID: it looks like 1a2b3c4d-1a2b-1a2b-1a2b-1a2b3c4d5e6f");
    await new Promise((r) => setTimeout(r, 800));
    this.addAccount("microsoft", "me@example.com");
  }

  async connectICloud(appleId: string): Promise<void> {
    this.addAccount("icloud", appleId);
  }

  async signInAgain(accountId: string): Promise<void> {
    for (const a of this.connections.accounts) if (a.id === accountId) a.connected = true;
  }

  async disconnectAccount(accountId: string): Promise<void> {
    this.connections.accounts = this.connections.accounts.filter((a) => a.id !== accountId);
    if (accountId === "google") this.connections.google.connected = false;
  }

  async connectTodoist(token: string): Promise<void> {
    if (!token) await new Promise((r) => setTimeout(r, 800));
    else if (token.trim().length < 10) throw new Error("Todoist did not accept this token");
    this.connections.todoist.connected = true;
  }

  async disconnectTodoist(): Promise<void> {
    this.connections.todoist.connected = false;
  }

  async addCalendarLink(
    name: string,
    url: string,
    color: string,
    service: LinkService,
  ): Promise<CalendarLink> {
    if (!/^(https?|webcals?):\/\//i.test(url.trim())) throw new Error("Use an http(s) or webcal link");
    const link = { id: `link-${++this.linksAdded}`, name, color, service };
    this.connections.links.push(link);
    return link;
  }

  async removeCalendarLink(id: string): Promise<void> {
    this.connections.links = this.connections.links.filter((l) => l.id !== id);
  }

  async openHelp(): Promise<void> {}

  async readCalendarFile(): Promise<CalendarFile> {
    const day = startOfDay(new Date());
    return {
      id: "file",
      name: "winter term.ics",
      skipped: 1,
      events: [
        {
          title: "Kick-off",
          start: at(day, 9),
          end: at(day, 10),
          allDay: false,
          location: "Room 1.07",
          repeats: false,
        },
        {
          title: "Lecture",
          start: at(addDays(day, 1), 10),
          end: at(addDays(day, 1), 12),
          allDay: false,
          repeats: true,
        },
        { title: "Holidays", start: addDays(day, 2), end: addDays(day, 5), allDay: true, repeats: false },
      ],
    };
  }

  async importEvents(_id: string, _calendarId: string, chosen: number[]) {
    await new Promise((r) => setTimeout(r, 400));
    return chosen.length > 2
      ? { added: [chosen[0]], problem: "No connection to Google Calendar: try again later." }
      : { added: chosen, problem: null };
  }

  private options: Settings = { ...DEFAULT_SETTINGS };

  async settings(): Promise<Settings> {
    return { ...this.options };
  }

  async changeSettings(changes: Partial<Settings>): Promise<Settings> {
    this.options = { ...this.options, ...changes };
    return { ...this.options };
  }

  async openFolder(): Promise<void> {}

  private claudeKey = false;
  private photosRead = 0;

  /** A fake poster, read as an event, then a task, then nothing, in turn. */
  readonly photos: PhotoSource = {
    connected: async () => this.claudeKey,
    connect: async (apiKey) => {
      await new Promise((r) => setTimeout(r, 400));
      if (apiKey.trim().length < 10) throw new Error("Claude did not accept the API key");
      this.claudeKey = true;
    },
    disconnect: async () => {
      this.claudeKey = false;
    },
    pick: async () => ({ id: "photo", preview: `data:image/svg+xml,${encodeURIComponent(POSTER)}` }),
    read: async () => {
      await new Promise((r) => setTimeout(r, 2500));
      const reading = mockReadings(new Date())[this.photosRead++ % 3];
      if (!reading) throw new Error("No event or task found in this photo");
      return reading;
    },
  };

  /** Addresses with "busy" are busy every day from 10 to 12; ones with "secret" do not say. */
  async busyTimes(emails: string[], range: DateRange): Promise<Record<string, DateRange[] | null>> {
    const days = daysInRange(range.start, range.end);
    const spans = (email: string) =>
      email.includes("busy") ? days.map((d) => ({ start: at(d, 10), end: at(d, 12) })) : [];
    return Object.fromEntries(emails.map((e) => [e, e.includes("secret") ? null : spans(e)]));
  }

  private saved: EventTemplate[] = [];

  async templates(): Promise<EventTemplate[]> {
    return this.saved;
  }

  async saveTemplate(template: EventTemplate): Promise<EventTemplate[]> {
    const others = this.saved.filter((x) => x.name.toLowerCase() !== template.name.toLowerCase());
    this.saved = [...others, { ...template, id: `template-${++this.ids}` }];
    return this.saved;
  }

  async deleteTemplate(id: string): Promise<EventTemplate[]> {
    this.saved = this.saved.filter((x) => x.id !== id);
    return this.saved;
  }

  async exportEvents(range: DateRange, calendarIds: string[]): Promise<number | null> {
    return this.events(range).filter((e) => calendarIds.includes(e.calendarId)).length;
  }

  async exportEvent(): Promise<boolean> {
    return true;
  }

  async pickAttachments(): Promise<PickedFile[]> {
    this.picked += 1;
    return [{ id: `file-${this.picked}`, name: `document-${this.picked}.pdf`, size: 48_213 }];
  }
}
