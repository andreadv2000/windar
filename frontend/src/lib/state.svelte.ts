import {
  addDays,
  addMonths,
  differenceInCalendarDays,
  isSameDay,
  isSameMonth,
  max,
  min,
  startOfDay,
  startOfMonth,
  subMonths,
} from "date-fns";
import { covers, unionRange } from "./calendarView";
import { daysInRange, eventsOnDay, monthGrid, tasksOnDay } from "./dates";
import { type Colored, ownColor } from "./eventColors";
import { taskInput } from "./eventDraft";
import { isLocked } from "./github";
import { errorText, t } from "./i18n";
import type {
  AppForm,
  Calendar,
  CalendarEvent,
  DataSource,
  DateRange,
  Project,
  ShapeRect,
  SourceStatus,
  Task,
} from "./types";

function errorMessage(err: unknown): string {
  return errorText(err);
}

const MONTHS_BACK = 3;
const MONTHS_AHEAD = 12;
/** The most days listed and loaded at once, as in the main window. */
const MAX_DAYS = 800;
const FALLBACK_COLOR = "#8e8e93";

const fits = (range: DateRange) => differenceInCalendarDays(range.end, range.start) <= MAX_DAYS;

export class WidgetState {
  now = $state(new Date());
  today = $state(startOfDay(new Date()));
  selected = $state(startOfDay(new Date()));
  /** Asks the agenda to scroll to a day; `n` changes on every request. */
  scrollRequest = $state<{ day: Date; n: number } | null>(null);
  /** The year whose months the calendar offers; null when it shows days. */
  pickerYear = $state<number | null>(null);
  /** Month shown in the calendar. */
  month = $state(startOfMonth(new Date()));
  calendars = $state<Calendar[]>([]);
  events = $state<CalendarEvent[]>([]);
  tasks = $state<Task[]>([]);
  /** Open tasks without a date. */
  undated = $state<Task[]>([]);
  /** The Todoist projects once loaded, for their names. */
  projectsKnown = $state<Project[]>([]);
  /** The range the data was last loaded for. */
  loaded = $state<DateRange | null>(null);
  error = $state<string | null>(null);
  /** Connection state of the sources; null with the mock source. */
  status = $state<SourceStatus | null>(null);

  /**
   * Days listed in the agenda: a fixed window around today, widened to the shown month; around that month
   * alone when it is so far away that the list would become slow.
   */
  range: DateRange = $derived.by(() => {
    const start = min([startOfMonth(subMonths(this.today, MONTHS_BACK)), startOfMonth(this.month)]);
    const end = max([
      startOfMonth(addMonths(this.today, MONTHS_AHEAD + 1)),
      startOfMonth(addMonths(this.month, 1)),
    ]);
    if (fits({ start, end })) return { start, end };
    return {
      start: startOfMonth(subMonths(this.month, MONTHS_BACK)),
      end: startOfMonth(addMonths(this.month, MONTHS_BACK + 1)),
    };
  });
  days: Date[] = $derived(daysInRange(this.range.start, this.range.end));

  /** What is on screen. */
  needed: DateRange = $derived.by(() => {
    const grid = monthGrid(this.month);
    const base = unionRange({ start: grid[0], end: addDays(grid[41], 1) }, this.range);
    if (this.pickerYear === null) return base;
    // The months on offer show how full they are, when their year is not too far away.
    const start = new Date(this.pickerYear, 0, 1);
    const wide = unionRange(base, { start, end: new Date(this.pickerYear + 1, 0, 1) });
    return fits(wide) ? wide : base;
  });

  private names = $derived(new Map(this.calendars.map((c) => [c.id, c.name])));
  private loading: Promise<void> = Promise.resolve();
  private colors = $derived(new Map(this.calendars.map((c) => [c.id, c.color])));

  constructor(private readonly source: DataSource) {}

  /** Its own color, or the one of its calendar. */
  eventColor = (event: Colored): string =>
    ownColor(event) ?? this.colors.get(event.calendarId) ?? FALLBACK_COLOR;
  calendarName = (calendarId: string): string => this.names.get(calendarId) ?? "";
  projectName = (projectId: string): string => this.projectsKnown.find((p) => p.id === projectId)?.name ?? "";

  itemsFor = (day: Date) => ({
    tasks: tasksOnDay(this.tasks, day, this.today),
    events: eventsOnDay(this.events, day),
  });

  /** The agenda was scrolled to `day`: the calendar follows. */
  select(day: Date): void {
    const d = startOfDay(day);
    if (!isSameDay(d, this.selected)) this.selected = d;
    if (!isSameMonth(d, this.month)) this.month = startOfMonth(d);
  }

  /** Choose a day: the calendar shows it and the agenda scrolls there. */
  focusOn(day: Date): void {
    this.select(day);
    this.scrollRequest = { day: this.selected, n: (this.scrollRequest?.n ?? 0) + 1 };
  }

  /** Another month: at today if it is this month, else at its 1st. */
  showMonth(month: Date): void {
    this.focusOn(isSameMonth(month, this.today) ? this.today : startOfMonth(month));
  }

  stepMonth(delta: number): void {
    this.showMonth(addMonths(this.month, delta));
  }

  stepWeek(delta: number): void {
    this.focusOn(addDays(this.selected, 7 * delta));
  }

  /** One load at a time: an older answer never replaces a newer one. */
  load(force = false): Promise<void> {
    this.loading = this.loading.then(() => this.run(force));
    return this.loading;
  }

  /** Load what the screen needs, unless it is there already. */
  ensureLoaded(): Promise<void> {
    this.loading = this.loading.then(() => (covers(this.loaded, this.needed) ? undefined : this.run(false)));
    return this.loading;
  }

  private async run(force: boolean): Promise<void> {
    const range = this.needed;
    try {
      const data = await this.source.load(range, force);
      this.calendars = data.calendars;
      this.events = data.events;
      this.tasks = data.tasks;
      this.undated = data.undated;
      this.loaded = range;
      this.status = data.status ?? null;
      this.error = null;
    } catch (err) {
      this.error = errorMessage(err);
    }
  }

  /** Accounts and calendar links. Changes reload everything. */
  get accounts(): DataSource {
    return this.source;
  }

  /** Run a change to the connected services, then reload all data. */
  async changeAccounts<T>(change: (source: DataSource) => Promise<T>): Promise<T> {
    const result = await change(this.source);
    await this.load(true);
    return result;
  }

  openDetails(kind: "event" | "task", id: string, day: Date, top: number): void {
    this.source.openDetails?.(kind, id, day, top).catch((err: unknown) => (this.error = errorMessage(err)));
  }

  openMainWindow(): void {
    this.source.openMainWindow?.().catch((err: unknown) => (this.error = errorMessage(err)));
  }

  /** Open a form in the main window. */
  openForm(form: AppForm): void {
    this.source.openForm?.(form).catch((err: unknown) => (this.error = errorMessage(err)));
  }

  /** The names of the projects are only an extra: without them tasks say "Todoist". */
  async loadProjects(): Promise<void> {
    if (this.projectsKnown.length > 0) return;
    try {
      this.projectsKnown = await this.source.todoistProjects();
    } catch (err) {
      console.warn("projects not loaded", err);
    }
  }

  async resizeWidget(width: number, height: number): Promise<void> {
    await this.source.resizeWidget?.(width, height);
  }

  async setShape(rects: ShapeRect[]): Promise<void> {
    await this.source.setShape?.(rects);
  }

  /** Show `task` in the list it belongs to. */
  private putTask(task: Task): void {
    const others = (list: Task[]) => list.filter((t) => t.id !== task.id);
    this.tasks = task.due ? [...others(this.tasks), task] : others(this.tasks);
    this.undated = task.due ? others(this.undated) : [...others(this.undated), task];
  }

  /** Give a task a date: it moves at once, and goes back if that cannot be saved. */
  async scheduleTask(original: Task, due: Date): Promise<void> {
    if (isLocked(original)) return;
    this.putTask({ ...original, due, dueTime: undefined });
    try {
      this.putTask(await this.source.updateTask(original, { ...taskInput(original), due, dueTime: null }));
    } catch (err) {
      this.putTask(original);
      this.error = t`Could not move the task: ${errorText(err)}`;
    }
  }

  /** Optimistic toggle: flip now, roll back if the source refuses. */
  async toggleTask(taskId: string): Promise<void> {
    const task = [...this.tasks, ...this.undated].find((t) => t.id === taskId);
    if (!task || isLocked(task)) return;
    const next = !task.completed;
    task.completed = next;
    try {
      await this.source.setTaskCompleted(taskId, next);
    } catch (err) {
      task.completed = !next;
      this.error = t`Could not update task: ${errorText(err)}`;
    }
  }

  /** Call periodically: what is on now moves on, and "today" after midnight. */
  tick(now: Date = new Date()): void {
    this.now = now;
    const d = startOfDay(now);
    if (!isSameDay(d, this.today)) this.today = d;
  }
}
