import {
  addDays,
  addMinutes,
  addMonths,
  differenceInCalendarDays,
  format,
  isSameDay,
  isSameMonth,
  max,
  min,
  startOfDay,
  startOfMonth,
} from "date-fns";
import { covers, unionRange, type ViewMode, viewRange } from "./calendarView";
import { daysInRange, eventsOnDay, monthGrid, tasksOnDay } from "./dates";
import { timeOn } from "./drag";
import { type Colored, ownColor } from "./eventColors";
import { eventInput, movedEvent, taskInput } from "./eventDraft";
import { isLocked } from "./github";
import { errorText, message, t } from "./i18n";
import { newEventCalendar, prefs } from "./prefs.svelte";
import { eventKeys, taskKey } from "./sideMenu";
import type {
  Answer,
  Calendar,
  CalendarEvent,
  DataSource,
  DateRange,
  HelpTopic,
  NewEventInput,
  NewTaskInput,
  PhotoSource,
  PickedFile,
  Place,
  Project,
  Scope,
  SearchResult,
  SourceStatus,
  Task,
} from "./types";

const FALLBACK_COLOR = "#8e8e93";
/** The sidebar's agenda lists every day from this many months before today... */
const AGENDA_MONTHS_BACK = 3;
/** ...to this many after (and further when the small calendar goes beyond). */
const AGENDA_MONTHS_AHEAD = 12;
/** The most days loaded at once (the bridge accepts up to ten years). */
const MAX_LOAD_DAYS = 800;

/** Shorter searches would find nearly everything. */
const MIN_QUERY = 2;

/** An event or task that was copied, or is to be. */
export type Copied = { kind: "event"; event: CalendarEvent } | { kind: "task"; task: Task };

const minutesIntoDay = (d: Date) => d.getHours() * 60 + d.getMinutes();
const clock = (minutes: number) => format(addMinutes(new Date(2000, 0, 1), minutes), "HH:mm");

function minutesOf(time: string): number {
  const [hours, minutes] = time.split(":").map(Number);
  return hours * 60 + minutes;
}

/** State of the main window: which view and day are shown, and the data loaded for them. */
export class AppState {
  today = $state(startOfDay(new Date()));
  mode = $state<ViewMode>(prefs.openingView);
  /** A day inside what the view shows. */
  cursor = $state(startOfDay(new Date()));
  /** Month of the sidebar's small calendar; it follows the agenda below it as that scrolls. */
  miniMonth = $state(startOfMonth(new Date()));
  /** The year whose months the small calendar offers; null when it shows days. */
  pickerYear = $state<number | null>(null);
  /** The day at the top of the sidebar's agenda. */
  focus = $state(startOfDay(new Date()));
  /** Asks the sidebar to scroll its agenda to a day; `n` changes on every request. */
  scrollRequest = $state<{ day: Date; n: number } | null>(null);
  calendars = $state<Calendar[]>([]);
  /** Replaced, never changed in place: watching each field of each event froze the app for half a second. */
  events = $state.raw<CalendarEvent[]>([]);
  tasks = $state<Task[]>([]);
  /** Open tasks without a date. */
  undated = $state<Task[]>([]);
  notice = $state<{ text: string; undo: boolean; n: number } | null>(null);
  /** What Ctrl+C took. */
  clipboard = $state<Copied | null>(null);
  /** What the last search found beyond the loaded days; null before one. */
  found = $state<SearchResult | null>(null);
  searching = $state(false);
  status = $state<SourceStatus | null>(null);
  /** Why the calendar could not be loaded. */
  loadError = $state<string | null>(null);
  /** Why the last change was not made; it stays until the next one, also when the data is loaded again. */
  error = $state<string | null>(null);
  /** The range the data was last loaded for. */
  loaded = $state<DateRange | null>(null);

  range: DateRange = $derived(viewRange(this.mode, this.cursor));
  /** Days the sidebar's agenda lists: a fixed window around today, widened to the small calendar's month. */
  agendaRange: DateRange = $derived({
    start: min([startOfMonth(addMonths(this.today, -AGENDA_MONTHS_BACK)), startOfMonth(this.miniMonth)]),
    end: max([
      startOfMonth(addMonths(this.today, AGENDA_MONTHS_AHEAD + 1)),
      startOfMonth(addMonths(this.miniMonth, 1)),
    ]),
  });
  agendaDays: Date[] = $derived(daysInRange(this.agendaRange.start, this.agendaRange.end));
  /**
   * Everything on screen: the view, the small calendar and the agenda. When that spans too long
   * (a view years away) only the view and the small calendar are loaded.
   */
  needed: DateRange = $derived.by(() => {
    const shown = unionRange(this.range, {
      start: monthGrid(this.miniMonth)[0],
      end: addDays(monthGrid(this.miniMonth)[41], 1),
    });
    const fits = (range: DateRange) => differenceInCalendarDays(range.end, range.start) <= MAX_LOAD_DAYS;
    const all = unionRange(shown, this.agendaRange);
    const base = fits(all) ? all : shown;
    if (this.pickerYear === null) return base;
    // The months on offer show how full they are, when their year is not too far away.
    const start = new Date(this.pickerYear, 0, 1);
    const wide = unionRange(base, { start, end: new Date(this.pickerYear + 1, 0, 1) });
    return fits(wide) ? wide : base;
  });
  writableCalendars: Calendar[] = $derived(this.calendars.filter((c) => c.canWrite));
  private colors = $derived(new Map(this.calendars.map((c) => [c.id, c.color])));
  private names = $derived(new Map(this.calendars.map((c) => [c.id, c.name])));
  private loading: Promise<void> | null = null;

  constructor(private readonly source: DataSource) {}

  get accounts(): DataSource {
    return this.source;
  }

  /** Its own color, or the one of its calendar. */
  eventColor = (event: Colored): string =>
    ownColor(event) ?? this.colors.get(event.calendarId) ?? FALLBACK_COLOR;
  calendarName = (calendarId: string): string => this.names.get(calendarId) ?? "";

  itemsFor = (day: Date) => ({
    events: eventsOnDay(this.events, day),
    tasks: tasksOnDay(this.tasks, day, this.today),
  });

  /** The events of any days, without showing them. */
  async eventsIn(range: DateRange): Promise<CalendarEvent[]> {
    if (covers(this.loaded, range)) return this.events;
    return (await this.source.load(range)).events;
  }

  /** Load what the screen needs; a no-op when it is already loaded, unless `force`. */
  async load(force = false): Promise<void> {
    const range = this.needed;
    if (!force && covers(this.loaded, range)) return;
    const run = async () => {
      try {
        const data = await this.source.load(range, force);
        this.calendars = data.calendars;
        this.events = data.events;
        this.tasks = data.tasks;
        this.undated = data.undated;
        this.leaveOut();
        if (force) this.found = null;
        this.status = data.status ?? null;
        this.loaded = range;
        this.loadError = null;
      } catch (err) {
        this.loadError = errorText(err);
      }
    };
    // One load at a time; a newer request runs after the current one.
    const previous = this.loading ?? Promise.resolve();
    const next = previous.then(run);
    this.loading = next;
    await next;
    if (this.loading === next) this.loading = null;
  }

  setMode(mode: ViewMode): void {
    this.mode = mode;
    this.focusOn(this.cursor);
  }

  /** Show `day` (keeping the view, or switching to `mode`); the sidebar follows. */
  show(day: Date, mode?: ViewMode): void {
    const to = startOfDay(day);
    if (mode) this.mode = mode;
    // Three days start on the cursor: one of them that is already shown stays where it is.
    const inSight = this.mode === "three" && this.range.start <= to && to < this.range.end;
    if (!inSight) this.cursor = to;
    this.focusOn(to);
  }

  /** Small calendar arrows: the next or previous month, at today if it is that month, else its 1st. */
  stepMiniMonth(delta: number): void {
    this.showMiniMonth(addMonths(this.miniMonth, delta));
  }

  showMiniMonth(month: Date): void {
    this.focusOn(isSameMonth(month, this.today) ? this.today : startOfMonth(month));
  }

  /** The same arrows when the small calendar shows a single week. */
  stepMiniWeek(delta: number): void {
    this.focusOn(addDays(this.focus, 7 * delta));
  }

  /** Put `day` at the top of the agenda and its month in the small calendar. */
  focusOn(day: Date): void {
    this.focusFromScroll(day);
    this.scrollRequest = { day: this.focus, n: (this.scrollRequest?.n ?? 0) + 1 };
  }

  /** The agenda was scrolled to `day`: the small calendar follows. */
  focusFromScroll(day: Date): void {
    const d = startOfDay(day);
    if (!isSameDay(d, this.focus)) this.focus = d;
    if (!isSameMonth(d, this.miniMonth)) this.miniMonth = startOfMonth(d);
  }

  goToday(): void {
    this.show(this.today);
  }

  /** A short message at the bottom of the window. `undo`: with a button that takes the change back. */
  say(text: string, undo = false): void {
    this.error = null;
    this.notice = { text, undo, n: (this.notice?.n ?? 0) + 1 };
  }

  findEvent(id: string): CalendarEvent | undefined {
    return this.events.find((e) => e.id === id) ?? this.found?.events.find((e) => e.id === id);
  }

  findTask(id: string): Task | undefined {
    const known = [...this.tasks, ...this.undated, ...(this.found?.tasks ?? [])];
    return known.find((t) => t.id === id);
  }

  subtasks(taskId: string): Task[] {
    return [...this.tasks, ...this.undated].filter((t) => t.parentId === taskId);
  }

  /** Show `task` in the list it belongs to, in place of the one it was. */
  private putTask(task: Task, replacedId = task.id): void {
    const others = (list: Task[]) => list.filter((t) => t.id !== replacedId && t.id !== task.id);
    this.tasks = task.due ? [...others(this.tasks), task] : others(this.tasks);
    this.undated = task.due ? others(this.undated) : [...others(this.undated), task];
  }

  /** Optimistic toggle: flip now, roll back if the source refuses. */
  async toggleTask(taskId: string): Promise<void> {
    const task = this.findTask(taskId);
    if (!task || isLocked(task)) return;
    const next = !task.completed;
    task.completed = next;
    try {
      await this.source.setTaskCompleted(taskId, next);
    } catch (err) {
      task.completed = !next;
      this.error = t`Could not update task: ${errorText(err)}`;
      return;
    }
    this.say(next ? t("Task completed") : t("Task reopened"), true);
    if (task.recurring) await this.load(true); // it moved on to its next date
  }

  async createEvent(input: NewEventInput, message = t("Event created")): Promise<CalendarEvent> {
    const event = await this.source.createEvent(input);
    this.say(message, true);
    if (input.recurrence)
      await this.load(true); // Google returns the series, not its occurrences
    else this.events = [...this.events.filter((e) => e.id !== event.id), event];
    return event;
  }

  async createTask(input: NewTaskInput, message = t("Task created")): Promise<Task> {
    const task = await this.source.createTask(input);
    this.putTask(task);
    this.say(message, true);
    return task;
  }

  async updateEvent(original: CalendarEvent, input: NewEventInput, scope: Scope = "one"): Promise<void> {
    const event = await this.source.updateEvent(original, input, scope);
    this.say(t("Event saved"), true);
    if (scope !== "one" || input.recurrence) await this.load(true);
    else this.events = [...this.events.filter((e) => e.id !== original.id && e.id !== event.id), event];
  }

  /** Dragged to another time: it stays where it was dropped while it is saved, and goes back if it cannot. */
  async moveEvent(original: CalendarEvent, input: NewEventInput, scope: Scope = "one"): Promise<void> {
    const { start, end, allDay } = input;
    const replace = (event: CalendarEvent) =>
      (this.events = this.events.map((e) => (e.id === original.id ? event : e)));
    replace({ ...original, start, end, allDay });
    try {
      await this.updateEvent(original, input, scope);
    } catch (err) {
      replace(original);
      this.error = t`Could not move the event: ${errorText(err)}`;
    }
  }

  async deleteEvent(event: CalendarEvent, scope: Scope, notify: boolean): Promise<void> {
    await this.source.deleteEvent(event.id, scope, notify);
    this.events = this.events.filter((e) => e.id !== event.id);
    this.found = null;
    this.say(scope === "one" ? t("Event deleted") : t("Events deleted"), true);
    if (scope !== "one") await this.load(true); // the other occurrences go too
  }

  async answerEvent(event: CalendarEvent, answer: Answer, scope: Scope): Promise<void> {
    await this.source.answerEvent(event.id, answer, scope);
    this.say(
      {
        accepted: t("You answered yes"),
        tentative: t("You answered maybe"),
        declined: t("You answered no"),
      }[answer],
      true,
    );
    await this.load(true);
  }

  async updateTask(original: Task, input: NewTaskInput): Promise<void> {
    const task = await this.source.updateTask(original, input);
    this.putTask(task, original.id);
    this.say(t("Task saved"), true);
  }

  async moveTask(original: Task, input: NewTaskInput): Promise<void> {
    const dueTime = input.due && input.dueTime ? timeOn(input.due, minutesOf(input.dueTime)) : undefined;
    const durationMinutes = dueTime ? (input.durationMinutes ?? original.durationMinutes) : null;
    this.putTask({ ...original, due: input.due, dueTime, durationMinutes });
    try {
      await this.updateTask(original, input);
    } catch (err) {
      this.putTask(original);
      this.error = t`Could not move the task: ${errorText(err)}`;
    }
  }

  async deleteTask(taskId: string): Promise<void> {
    await this.source.deleteTask(taskId);
    const gone = (t: Task) => t.id === taskId || t.parentId === taskId;
    this.tasks = this.tasks.filter((t) => !gone(t));
    this.undated = this.undated.filter((t) => !gone(t));
    this.found = null;
    this.say(t("Task deleted"), true);
  }

  private stepping = false;

  /** Ctrl+Z and Ctrl+Y. */
  async step(way: "undo" | "redo"): Promise<void> {
    if (this.stepping) return;
    this.stepping = true;
    try {
      const label = await this.source[way]();
      const done = way === "undo" ? t("Undone") : t("Redone");
      const nothing = way === "undo" ? t("Nothing to undo") : t("Nothing to redo");
      this.say(label ? `${done}: ${message(label)}` : nothing);
      if (label) await this.load(true);
    } catch (err) {
      this.error =
        way === "undo" ? t`Could not undo: ${errorText(err)}` : t`Could not redo: ${errorText(err)}`;
    } finally {
      this.stepping = false;
    }
  }

  /** Events go to their own calendar, or the one for new events. */
  private copyInput(event: CalendarEvent): NewEventInput {
    const calendarId = this.canEdit(event.calendarId)
      ? event.calendarId
      : newEventCalendar(this.writableCalendars)?.id;
    if (!calendarId) throw new Error(t("There is no calendar to add events to"));
    return { ...eventInput(event), calendarId };
  }

  /**
   * A copy of an event or task: at the same time, or on `day` (at `minutes` after midnight, if given).
   * A copied event does not repeat and invites nobody.
   */
  async copyTo(item: Copied, day?: Date, minutes?: number): Promise<void> {
    try {
      if (item.kind === "event") {
        const { event } = item;
        const input = this.copyInput(event);
        if (!day) return void (await this.createEvent(input, t("Event duplicated")));
        const at = minutes ?? minutesIntoDay(event.start);
        const allDay = event.allDay && minutes === undefined;
        const { start, end } = movedEvent(event, timeOn(day, allDay ? 0 : at), allDay);
        await this.createEvent({ ...input, start, end, allDay }, t("Event pasted"));
      } else {
        const input = { ...taskInput(item.task), parentId: item.task.parentId ?? undefined };
        if (!day) return void (await this.createTask(input, t("Task duplicated")));
        const dueTime = minutes === undefined ? input.dueTime : clock(minutes);
        await this.createTask({ ...input, due: startOfDay(day), dueTime }, t("Task pasted"));
      }
    } catch (err) {
      this.error = t`Could not copy: ${errorText(err)}`;
    }
  }

  async clearProblems(): Promise<void> {
    await this.source.clearProblems();
    if (this.status) this.status = { ...this.status, problems: [] };
  }

  private searchRun = 0;

  /** Look for `query` in the services themselves, beyond the loaded days. */
  async searchEverywhere(query: string): Promise<void> {
    const run = ++this.searchRun;
    this.searching = query.trim().length >= MIN_QUERY;
    if (!this.searching) {
      this.found = null;
      return;
    }
    try {
      const found = await this.source.search(query);
      if (run === this.searchRun) this.found = found;
    } catch (err) {
      console.warn("search failed", err);
      if (run === this.searchRun)
        this.found = { events: [], tasks: [], unavailable: [t("beyond the loaded days")] };
    } finally {
      if (run === this.searchRun) this.searching = false;
    }
  }

  /** Todoist projects once loaded (see projects()), for their names and colors. */
  projectsKnown = $state<Project[]>([]);

  /** Whether events of this calendar can be changed (not a read-only or link calendar). */
  canEdit = (calendarId: string): boolean => this.calendars.some((c) => c.id === calendarId && c.canWrite);
  /** An invitation can be answered and removed, but only its organizer moves it. */
  canMove = (event: CalendarEvent): boolean => this.canEdit(event.calendarId) && event.canModify !== false;

  /** Run a change to the connected services, then reload everything. */
  async changeAccounts<T>(change: (source: DataSource) => Promise<T>): Promise<T> {
    const result = await change(this.source);
    this.projectList = null;
    this.labelList = null;
    await this.load(true);
    return result;
  }

  /** Being hidden: left out at once, also of data that was asked for before. */
  private hiding = new Set<string>();
  private showing = 0;

  private leaveOut(): void {
    if (this.hiding.size === 0) return;
    const stays = (task: Task) => !this.hiding.has(taskKey(task));
    this.events = this.events.filter((e) => !eventKeys(e).some((key) => this.hiding.has(key)));
    this.tasks = this.tasks.filter(stays);
    this.undated = this.undated.filter(stays);
  }

  /** Show or hide calendars and projects (ShowOption.key). After several in a row it loads only once. */
  async setShown(keys: string[], shown: boolean): Promise<void> {
    for (const key of keys) {
      if (shown) this.hiding.delete(key);
      else this.hiding.add(key);
    }
    this.leaveOut();
    this.showing++;
    try {
      await this.source.setAllShown(keys, shown);
    } catch (err) {
      for (const key of keys) this.hiding.delete(key);
      throw err;
    } finally {
      this.showing--;
      if (this.showing === 0) {
        await this.load(true);
        if (this.showing === 0) this.hiding.clear();
      }
    }
  }

  private projectList: Promise<Project[]> | null = null;

  projects(): Promise<Project[]> {
    this.projectList ??= this.source.todoistProjects().then(
      (list) => {
        this.projectsKnown = list;
        return list;
      },
      (err: unknown) => {
        this.projectList = null;
        throw err;
      },
    );
    return this.projectList;
  }

  private labelList: Promise<string[]> | null = null;

  labels(): Promise<string[]> {
    this.labelList ??= this.source.todoistLabels().catch((err: unknown) => {
      this.labelList = null;
      throw err;
    });
    return this.labelList;
  }

  searchPlaces(query: string): Promise<Place[]> {
    return this.source.searchPlaces(query);
  }

  pickAttachments(): Promise<PickedFile[]> {
    return this.source.pickAttachments();
  }

  get photos(): PhotoSource {
    return this.source.photos;
  }

  openHelp(topic: HelpTopic): Promise<void> {
    return this.source.openHelp(topic);
  }

  openLink(url: string): void {
    if (this.source.openLink)
      this.source.openLink(url).catch((err: unknown) => (this.error = errorText(err)));
    else window.open(url, "_blank", "noopener");
  }

  /** Call every minute: moves "today" forward after midnight. */
  tick(now: Date = new Date()): void {
    const d = startOfDay(now);
    if (!isSameDay(d, this.today)) this.today = d;
  }
}
