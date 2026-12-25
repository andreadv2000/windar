<script lang="ts">
import { differenceInMinutes, format, parse, parseISO, startOfDay } from "date-fns";
import { flushSync, onMount, tick, untrack } from "svelte";
import { cubicOut } from "svelte/easing";
import { prefersReducedMotion } from "svelte/motion";
import { AppState, type Copied } from "./lib/appState.svelte";
import { alwaysEmails } from "./lib/calendarAccounts";
import {
  followDay,
  type GridItem,
  hasColumns,
  type SearchFilter,
  type SearchHit,
  search,
  searchGroups,
  stepCursor,
  VIEW_MODES,
  type ViewMode,
  viewHeading,
  viewTitle,
} from "./lib/calendarView";
import AgendaView from "./lib/components/app/AgendaView.svelte";
import CalendarsPage from "./lib/components/app/CalendarsPage.svelte";
import ContextMenu, { type MenuItem } from "./lib/components/app/ContextMenu.svelte";
import DayCard from "./lib/components/app/DayCard.svelte";
import ExportSheet from "./lib/components/app/ExportSheet.svelte";
import ImportSheet from "./lib/components/app/ImportSheet.svelte";
import ItemDetails from "./lib/components/app/ItemDetails.svelte";
import Modal from "./lib/components/app/Modal.svelte";
import MonthView from "./lib/components/app/MonthView.svelte";
import PageBar from "./lib/components/app/PageBar.svelte";
import Popover from "./lib/components/app/Popover.svelte";
import PrintView from "./lib/components/app/PrintView.svelte";
import SearchPanel from "./lib/components/app/SearchPanel.svelte";
import ServiceGuide from "./lib/components/app/ServiceGuide.svelte";
import SettingsPage from "./lib/components/app/SettingsPage.svelte";
import Sidebar from "./lib/components/app/Sidebar.svelte";
import SideMenu from "./lib/components/app/SideMenu.svelte";
import TimeGrid from "./lib/components/app/TimeGrid.svelte";
import Toast from "./lib/components/app/Toast.svelte";
import Toolbar from "./lib/components/app/Toolbar.svelte";
import WeatherPanel from "./lib/components/app/WeatherPanel.svelte";
import YearView from "./lib/components/app/YearView.svelte";
import NewItemSheet from "./lib/components/NewItemSheet.svelte";
import ScopeChoice from "./lib/components/ScopeChoice.svelte";
import StatusBanner from "./lib/components/StatusBanner.svelte";
import { dayKey, dayLabel, daysInRange } from "./lib/dates";
import type { Drop, GridPoint } from "./lib/drag";
import { type Editing, movedEvent, taskInput } from "./lib/eventDraft";
import { isLocked } from "./lib/github";
import { count, errorText, t } from "./lib/i18n";
import { listenToSettings, prefs } from "./lib/prefs.svelte";
import { guideOf } from "./lib/serviceGuides";
import { keysOf, keysText, recorder, type WindowShortcut, windowShortcut } from "./lib/shortcut";
import type {
  CalendarEvent,
  CalendarFile,
  CommandDetail,
  DataSource,
  NewTaskInput,
  Scope,
  ServiceId,
  Task,
  WindowAction,
} from "./lib/types";
import { dayWeather, degrees, skyOf, skyText } from "./lib/weather";
import { WeatherState } from "./lib/weather.svelte";
import { listenToFrame } from "./lib/windowFrame.svelte";

/**
 * The main Windar window: sidebar, toolbar and the Day, Week, Month or Year view. "My calendars", the
 * guides that connect services and the settings take the place of the toolbar and view.
 */
interface Props {
  source: DataSource;
  native: boolean;
}

let { source, native }: Props = $props();

// svelte-ignore state_referenced_locally
const app = new AppState(source);
// svelte-ignore state_referenced_locally
const weather = new WeatherState(source);
let now = $state(new Date());
let maximized = $state(false);

type Open =
  | { kind: "event"; event: CalendarEvent; anchor: HTMLElement }
  | { kind: "task"; task: Task; anchor: HTMLElement }
  | { kind: "day"; day: Date; anchor: HTMLElement }
  | { kind: "weather"; day: Date; anchor: HTMLElement }
  | null;
let open = $state<Open>(null);
let newItem = $state<{
  day: Date;
  atMinutes?: number;
  untilMinutes?: number;
  task?: boolean;
  undated?: boolean;
} | null>(null);
/** The item that Ctrl+C, Ctrl+D and Delete act on: the last one clicked. */
let selected = $state<{ kind: "event" | "task"; id: string } | null>(null);
$effect(() => {
  if (open?.kind === "event" || open?.kind === "task")
    selected = { kind: open.kind, id: open.kind === "event" ? open.event.id : open.task.id };
});
let menu = $state<{ x: number; y: number; label: string; items: MenuItem[] } | null>(null);
/** The day the keyboard goes to once the view shows it. */
let focusDay = $state<string | null>(null);

/** The arrows went past the shown days: the view follows. */
function followKeys(day: string): void {
  const date = followDay(app.mode, parse(day, "yyyy-MM-dd", new Date()), app.range);
  app.cursor = date;
  focusDay = dayKey(date);
}

function focusItem(item: GridItem | null): void {
  focusDay = null; // reached: later changes of the view leave the focus alone
  selected = item && { kind: item.kind, id: item.kind === "event" ? item.event.id : item.task.id };
}

/** The place in the view under the pointer, where Ctrl+V pastes. */
let hovered: GridPoint | null = null;
const viewKey = $derived(`${app.mode}${app.range.start.getTime()}`);
// In another week or month, neither the place nor the item is on screen any more.
$effect(() => {
  void viewKey;
  hovered = null;
  selected = null;
  // Nor is the day whose weather is open; the weather of now stays, in the bar.
  untrack(() => {
    if (open?.kind === "weather" && open.anchor !== weatherButton) open = null;
  });
});

let weatherButton = $state<HTMLButtonElement>();
/** What the bar says of the weather. */
const weatherPill = $derived.by(() => {
  const { report } = weather;
  if (!report) return null;
  const on = open?.kind === "weather" && open.anchor === weatherButton;
  if (!report.city)
    return { sky: null, text: t("Set city"), label: t("Weather in your city"), old: false, open: on };
  const { forecast } = report;
  if (!forecast) return { sky: "cloud" as const, text: "–", label: t("Weather"), old: true, open: on };
  const { code, isDay, temperature } = forecast;
  return {
    sky: skyOf(code, isDay),
    text: degrees(temperature),
    label: t`Weather in ${report.city.name}: ${degrees(temperature)}, ${skyText(code)}`,
    old: report.offline,
    open: on,
  };
});

function toggleWeather(day: Date, anchor: HTMLElement | undefined): void {
  if (!anchor) return;
  const again = open?.kind === "weather" && open.anchor === anchor;
  open = again ? null : { kind: "weather", day, anchor };
}

/** A day chosen among those of the weather, pointed out for a moment. */
const PICKED_MS = 2500;
let picked = $state<Date | null>(null);
$effect(() => {
  if (!picked) return;
  const timer = setTimeout(() => (picked = null), PICKED_MS);
  return () => clearTimeout(timer);
});
/** A question before changing a repeating event, or one with guests. */
let question = $state.raw<{
  title: string;
  scopes: Scope[];
  guests: boolean;
  emailedBy: string | null;
  action: string;
  danger: boolean;
  run: (scope: Scope, notify: boolean) => Promise<void>;
} | null>(null);
/** The event or task the edit form is open for. */
let editItem = $state<Editing | null>(null);

/** An .ics file opened with Windar. */
let calendarFile = $state.raw<CalendarFile | null>(null);

/** The page for paper is only made while printing. */
let printing = $state(false);
let exporting = $state(false);

function print(): void {
  menuOpen = false;
  open = null;
  flushSync(() => (printing = true));
  window.print();
}

function exportEvent(event: CalendarEvent): void {
  open = null;
  source
    .exportEvent(event)
    .then((saved) => saved && app.say(t`Exported ${count(1, "event")}`))
    .catch((err: unknown) => (app.error = errorText(err)));
}

type Page =
  | { name: "calendar" }
  | { name: "calendars" }
  | { name: "settings" }
  /** `account`: its guide in ACCOUNT_GUIDES. */
  | { name: "guide"; service: ServiceId; account: boolean };
let page = $state<Page>({ name: "calendar" });
let menuOpen = $state(false);
let menuByKey = $state(false);
let menuButton = $state<HTMLButtonElement>();
/** The service just connected with its guide. */
let justConnected = $state<ServiceId | null>(null);

function goTo(next: Page): void {
  menuOpen = false;
  open = null;
  searchOpen = false;
  if (next.name === "calendar") justConnected = null;
  page = next;
}

function goBack(): void {
  goTo(page.name === "guide" ? { name: "calendars" } : { name: "calendar" });
}

function closeMenu(): void {
  menuOpen = false;
  menuButton?.focus();
}

// The toolbar's search: the field's text, whether its results are open, and which hit is active.
let query = $state("");
let searchOpen = $state(false);
let searchFilter = $state<SearchFilter>("all");
let activeHit = $state(0);
let searchInput = $state<HTMLInputElement>();
let searchBox = $state<HTMLElement>();
/** Everything known: what is loaded, and what the services found further away. */
const searchable = $derived.by(() => {
  const events = new Map([...(app.found?.events ?? []), ...app.events].map((e) => [e.id, e]));
  const tasks = new Map([...(app.found?.tasks ?? []), ...app.tasks, ...app.undated].map((t) => [t.id, t]));
  return { events: [...events.values()], tasks: [...tasks.values()] };
});
const allHits = $derived(search(searchable.events, searchable.tasks, query, Number.POSITIVE_INFINITY));
/** Wait for a pause in the typing before asking the services. */
const SEARCH_DELAY_MS = 350;
$effect(() => {
  const text = query;
  if (!searchOpen) return;
  const timer = setTimeout(() => app.searchEverywhere(text), SEARCH_DELAY_MS);
  return () => clearTimeout(timer);
});
const searchCounts = $derived({
  all: allHits.length,
  event: allHits.filter((h) => h.kind === "event").length,
  task: allHits.filter((h) => h.kind === "task").length,
});
const groups = $derived(searchGroups(allHits, searchFilter, app.today));
const ordered = $derived(groups.flatMap((g) => g.hits));
const activeKey = $derived(ordered[activeHit] ? `${ordered[activeHit].kind}${ordered[activeHit].id}` : null);
const showResults = $derived(searchOpen && query.trim() !== "");
// A new query or filter starts again from the first hit.
$effect(() => {
  void query;
  void searchFilter;
  activeHit = 0;
});

/**
 * From one view to another as a zoom: into a month, a week, a day, and out again. `towards`: the place
 * clicked in the view, if that is what led on.
 */
const ZOOM_MS = 380;
let zoomingIn = false;
let zoomedFrom: ViewMode = "week";
let clicked = { x: 0, y: 0, at: 0 };
$effect.pre(() => {
  zoomingIn = VIEW_MODES.indexOf(app.mode) < VIEW_MODES.indexOf(zoomedFrom);
  zoomedFrom = app.mode;
});
function zoom(node: HTMLElement, { leaving }: { leaving: boolean }) {
  const box = node.getBoundingClientRect();
  const byClick = performance.now() - clicked.at < 1500;
  node.style.transformOrigin = byClick ? `${clicked.x - box.left}px ${clicked.y - box.top}px` : "";
  // Zooming in, the old view grows past the eye and the new one comes up from below; out, the reverse.
  const far = zoomingIn === leaving ? 0.3 : -0.14;
  return {
    duration: prefersReducedMotion.current ? 0 : leaving ? ZOOM_MS * 0.6 : ZOOM_MS,
    easing: cubicOut,
    css: (shown: number, hidden: number) => `opacity: ${shown}; transform: scale(${1 + far * hidden});`,
  };
}

const days = $derived(daysInRange(app.range.start, app.range.end));
const title = $derived(viewTitle(app.mode, app.cursor));
const heading = $derived(viewHeading(app.mode, app.cursor, app.today));
const task = $derived.by(() => {
  const shown = open;
  if (shown?.kind !== "task") return null;
  return app.findTask(shown.task.id) ?? shown.task;
});
/** Its details are open: as it is now, also after a change. */
const shownEvent = $derived(open?.kind === "event" ? (app.findEvent(open.event.id) ?? open.event) : null);

// A task's details name its project: load the project list once one is opened.
$effect(() => {
  if (open?.kind === "task") app.projects().catch(() => {});
});

// Load whatever the screen needs whenever it changes (served from the cache when possible).
let placedAgenda = false;

$effect(() => {
  void app.needed;
  app.load().then(() => {
    // Once the first data is in, put today at the top of the sidebar's agenda.
    if (!placedAgenda) {
      placedAgenda = true;
      app.focusOn(app.focus);
    }
  });
});

/** Asked for by the tray icon, the jump list, a global shortcut, the widget or an .ics file. */
async function run({ action, day, undated, id }: CommandDetail): Promise<void> {
  if (action === "import") {
    try {
      calendarFile = await source.readCalendarFile();
      if (calendarFile) goTo({ name: "calendar" });
    } catch (err) {
      app.error = errorText(err);
    }
    return;
  }
  if (recorder.take && action !== "edit-task") {
    recorder.take(keysOf(action)); // pressed to choose keys in Settings, not to be used
    return;
  }
  if (editItem || question || newItem) return; // what is being written stays
  goTo({ name: "calendar" });
  if (action === "today") app.goToday();
  else if (action === "search") focusSearch();
  else if (action === "edit-task") {
    await app.load(); // the window may only just have been made
    const task = app.findTask(id ?? "");
    if (task) edit({ kind: "task", task });
  } else newItem = { day: day ? parseISO(day) : app.today, task: action === "new-task", undated };
}

function windowAction(action: WindowAction): void {
  source.windowControl?.(action).catch((err: unknown) => console.warn("window action failed", err));
}

function showDay(day: Date, mode: ViewMode = "day"): void {
  goTo({ name: "calendar" });
  app.show(day, mode);
}

/** The view that shows a day picked elsewhere: the present one, unless its days are too small. */
const dayMode = $derived<ViewMode>(app.mode === "year" || app.mode === "month" ? "day" : app.mode);

/** A search result: Ctrl+Enter shows its day, else its details open under the field. */
function pickHit(hit: SearchHit, showItsDay = false): void {
  searchOpen = false;
  if (showItsDay && hit.when) {
    showDay(hit.when);
    return;
  }
  const anchor = searchBox;
  if (!anchor) return;
  if (hit.kind === "event") {
    const event = app.findEvent(hit.id);
    if (event) open = { kind: "event", event, anchor };
  } else {
    const found = app.findTask(hit.id);
    if (found) open = { kind: "task", task: found, anchor };
  }
}

function onsearchkey(e: KeyboardEvent): void {
  if (e.key === "Escape") {
    e.preventDefault();
    e.stopPropagation();
    if (showResults) searchOpen = false;
    else {
      query = "";
      searchInput?.blur();
    }
    return;
  }
  searchOpen = true;
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    if (ordered.length)
      activeHit = (activeHit + (e.key === "ArrowDown" ? 1 : -1) + ordered.length) % ordered.length;
  } else if (e.key === "Enter" && ordered[activeHit]) {
    e.preventDefault();
    pickHit(ordered[activeHit], e.ctrlKey || e.metaKey);
  }
}

/** The field is no longer in use once focus goes anywhere but its results. */
function onsearchblur(to: Element | null): void {
  if (to?.closest("[data-search-results]")) return;
  searchOpen = false;
}

/** The search field is back only once the calendar is. */
function focusSearch(): void {
  if (page.name !== "calendar") goTo({ name: "calendar" });
  tick().then(() => {
    searchInput?.focus();
    searchInput?.select();
  });
}

function openSearch(): void {
  open = null;
  searchOpen = true;
}

function current(item: { kind: "event" | "task"; id: string } | null): Copied | null {
  if (item?.kind === "event") {
    const event = app.findEvent(item.id);
    return event ? { kind: "event", event } : null;
  }
  const found = item && app.findTask(item.id);
  return found ? { kind: "task", task: found } : null;
}

/** Says so when it is something of GitHub, which cannot be changed or copied here. */
function refused(item: Copied): boolean {
  if (item.kind === "event" || !isLocked(item.task)) return false;
  app.say(t("This is read-only: open it on GitHub to change it"));
  return true;
}

function copy(item: Copied): void {
  if (refused(item)) return;
  app.clipboard = $state.snapshot(item) as Copied;
  app.say(t`Copied “${item.kind === "event" ? item.event.title : item.task.content}”`);
}

/** Where the pointer is, else on the day shown and at the copied item's own time. */
function paste(at: GridPoint | null): void {
  if (app.clipboard) app.copyTo(app.clipboard, at?.day ?? app.cursor, at?.minutes ?? undefined);
}

function edit(item: Copied): void {
  if (refused(item)) return;
  open = null;
  editItem = item;
}

function hasGuests(event: CalendarEvent): boolean {
  return event.canModify !== false && (event.attendees ?? []).some((a) => !a.me);
}

/** Do it at once, or first ask which events of a series, and whether to email the guests. */
function ask(
  event: CalendarEvent,
  title: string,
  action: string,
  run: (scope: Scope, notify: boolean) => Promise<void>,
): void {
  const guests = hasGuests(event);
  if (!event.recurring && !guests) {
    run("one", false).catch((err: unknown) => (app.error = errorText(err)));
    return;
  }
  const scopes: Scope[] = event.recurring ? ["one", "following", "all"] : [];
  const emailedBy = alwaysEmails(event.calendarId);
  question = { title, scopes, guests, emailedBy, action, danger: action === t("Delete"), run };
}

function remove(item: Copied): void {
  if (refused(item)) return;
  open = null;
  if (item.kind === "event") {
    const { event } = item;
    if (!app.canEdit(event.calendarId)) {
      app.say(t("This calendar is read-only"));
      return;
    }
    ask(event, t`Delete “${event.title}”?`, t("Delete"), (scope, notify) =>
      app.deleteEvent(event, scope, notify),
    );
  } else
    app
      .deleteTask(item.task.id)
      .catch((err: unknown) => (app.error = t`Could not delete the task: ${errorText(err)}`));
}

/** Dropped at another time, or given another length. */
function move(item: GridItem, { start, allDay, end }: Drop): void {
  if (item.kind === "task") {
    const { task: moved } = item;
    const time = allDay ? null : format(start, "HH:mm");
    const input: NewTaskInput = { ...taskInput(moved), due: startOfDay(start), dueTime: time };
    if (end) input.durationMinutes = differenceInMinutes(end, start);
    const longer = end !== undefined && input.durationMinutes !== moved.durationMinutes;
    if (longer || moved.due?.getTime() !== input.due?.getTime() || taskInput(moved).dueTime !== time)
      app.moveTask(moved, input);
    return;
  }
  const { event } = item;
  const input = movedEvent(event, start, allDay, end);
  const same = input.start.getTime() === event.start.getTime() && input.end.getTime() === event.end.getTime();
  if (same && allDay === event.allDay) return;
  ask(event, t`Move “${event.title}”?`, t("Move"), (scope, notify) =>
    app.moveEvent(event, { ...input, notifyGuests: notify }, scope),
  );
}

function itemMenu(e: MouseEvent, item: GridItem, at: GridPoint | null = null): void {
  e.preventDefault();
  open = null;
  const anchor = e.currentTarget as HTMLElement;
  const items: MenuItem[] = [{ label: t("Open"), action: () => (open = { ...item, anchor }) }];
  if (item.kind === "event") {
    const { event } = item;
    selected = { kind: "event", id: event.id };
    const link = event.meetingLink;
    const locked = !app.canEdit(event.calendarId);
    if (link) items.push({ label: t("Join the meeting"), action: () => app.openLink(link) });
    items.push({ label: t("Edit"), disabled: locked, action: () => edit(item) });
  } else {
    const { task } = item;
    selected = { kind: "task", id: task.id };
    const { link } = task;
    if (isLocked(task)) {
      if (link) items.push({ label: t("Open on GitHub"), action: () => app.openLink(link) });
      menu = { x: e.clientX, y: e.clientY, label: t("Item"), items };
      return;
    }
    items.push(
      { label: task.completed ? t("Reopen") : t("Complete"), action: () => app.toggleTask(task.id) },
      { label: t("Edit"), action: () => edit(item) },
    );
  }
  items.push(
    { label: t("Copy"), keys: "Ctrl+C", apart: true, action: () => copy(item) },
    { label: t("Duplicate"), keys: keysText("app-duplicate"), action: () => app.copyTo(item) },
  );
  if (at)
    items.push({ label: t("Paste here"), keys: "Ctrl+V", disabled: !app.clipboard, action: () => paste(at) });
  const fixed = item.kind === "event" && !app.canEdit(item.event.calendarId);
  items.push({
    label: t("Delete"),
    keys: "Del",
    apart: true,
    danger: true,
    disabled: fixed,
    action: () => remove(item),
  });
  menu = { x: e.clientX, y: e.clientY, label: t("Item"), items };
}

function gridMenu(e: MouseEvent, item: GridItem | null, at: GridPoint): void {
  if (item) {
    itemMenu(e, item, at);
    return;
  }
  open = null;
  const { day, minutes } = at;
  const atMinutes = minutes ?? undefined;
  menu = {
    x: e.clientX,
    y: e.clientY,
    label: t("Day"),
    items: [
      { label: t("New event"), action: () => (newItem = { day, atMinutes }) },
      { label: t("New task"), action: () => (newItem = { day, atMinutes, task: true }) },
      { label: t("Paste"), keys: "Ctrl+V", apart: true, disabled: !app.clipboard, action: () => paste(at) },
      { label: t("Undo"), keys: "Ctrl+Z", action: () => step("undo") },
    ],
  };
}

function step(way: "undo" | "redo"): void {
  open = null;
  app.step(way);
}

/** The ones that never change: Ctrl+Z, Ctrl+C... Returns whether the key was one of them. */
function onshortcut(e: KeyboardEvent): boolean {
  const key = e.key.toLowerCase();
  const item = current(selected);
  if (e.repeat && key === "v") return true; // held down: one copy is enough
  if (key === "z") step(e.shiftKey ? "redo" : "undo");
  else if (key === "y") step("redo");
  else if (page.name !== "calendar") return false;
  else if (key === "v" && app.clipboard) paste(hovered);
  else if (key === "c" && item && !window.getSelection()?.toString()) copy(item);
  else return false;
  return true;
}

/** The day of the grid that the keyboard is on. */
function focusedDay(target: HTMLElement): Date | null {
  const key = target.closest<HTMLElement>("[data-nav-day]")?.dataset.navDay;
  return key ? parse(key, "yyyy-MM-dd", new Date()) : null;
}

function useShortcut(id: WindowShortcut, e: KeyboardEvent, target: HTMLElement): void {
  const item = current(selected);
  if (id === "app-new" || id === "app-new-task")
    newItem = { day: focusedDay(target) ?? app.cursor, task: id === "app-new-task" };
  else if (id === "app-today") app.goToday();
  else if (id === "app-search") focusSearch();
  else if (id === "app-settings") goTo({ name: "settings" });
  else if (id === "app-duplicate" || id === "app-print" || id === "app-refresh") {
    if (e.repeat) return; // held down: once is enough
    if (id === "app-print") print();
    else if (id === "app-refresh") app.load(true);
    else if (item && !refused(item)) app.copyTo(item);
  } else app.setMode(id.slice("app-".length) as ViewMode);
}

function onkeydown(e: KeyboardEvent): void {
  const target = e.target as HTMLElement;
  if (newItem || editItem || question || menu || calendarFile || exporting) return;
  if (e.key === "Escape" && menuOpen) {
    closeMenu();
    return;
  }
  if (target.closest("input, textarea, select, [contenteditable]")) return;
  if (e.key === "Escape" && page.name !== "calendar" && !open) {
    goBack();
    return;
  }
  const shortcut = windowShortcut(e);
  if (shortcut === "app-search") {
    e.preventDefault();
    focusSearch();
    return;
  }
  if ((e.ctrlKey || e.metaKey) && !e.altKey && onshortcut(e)) {
    e.preventDefault();
    return;
  }
  const item = current(selected);
  if (e.key === "Delete" && item && page.name === "calendar" && !menuOpen) {
    e.preventDefault();
    remove(item);
    return;
  }
  if (e.key === "Escape" && !open) selected = null;
  // The other keys are for the calendar: they do nothing while it is out of sight.
  if (page.name !== "calendar" || (menuOpen && shortcut !== "app-print")) return;
  if (shortcut) {
    e.preventDefault();
    useShortcut(shortcut, e, target);
    return;
  }
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const keys: Record<string, () => void> = {
    ArrowLeft: () => (app.cursor = stepCursor(app.mode, app.cursor, -1)),
    ArrowRight: () => (app.cursor = stepCursor(app.mode, app.cursor, 1)),
    // Into the grid: from there the arrows go through days and events.
    ArrowDown: () => (focusDay = dayKey(app.cursor)),
    ArrowUp: () => (focusDay = dayKey(app.cursor)),
  };
  const action = keys[e.key];
  if (action) {
    e.preventDefault();
    action();
  }
}

$effect(() => {
  const refresh = setInterval(() => app.load(true), prefs.refreshMinutes * 60 * 1000);
  return () => clearInterval(refresh);
});

onMount(() => {
  listenToSettings(source);
  listenToFrame(source);
  document.body.classList.add("windar-app");
  const stopWeather = weather.start();
  const clock = setInterval(() => {
    now = new Date();
    app.tick(now);
  }, 30 * 1000);
  window.__wincalRefresh = () => app.load(true);
  window.__wincalChanged = () => app.load(true);
  window.__windarShowDay = (day: string) => {
    const d = parse(day, "yyyy-MM-dd", new Date());
    if (!Number.isNaN(d.getTime())) showDay(d, dayMode);
  };
  window.__windarCommand = run;
  window.__windarMaximized = (value: boolean) => (maximized = value);
  return () => {
    clearInterval(clock);
    stopWeather();
  };
});
</script>

<svelte:window {onkeydown} onafterprint={() => (printing = false)} />

{#if printing}
  <PrintView
    {title}
    mode={app.mode}
    cursor={app.cursor}
    {days}
    itemsFor={app.itemsFor}
    eventColor={app.eventColor}
    calendarName={app.calendarName}
  />
{/if}

<div class="app" class:native>
  <Sidebar
    today={app.today}
    {now}
    cursor={app.cursor}
    mode={app.mode}
    miniMonth={app.miniMonth}
    focus={app.focus}
    days={app.agendaDays}
    scrollRequest={app.scrollRequest}
    itemsFor={app.itemsFor}
    events={app.events}
    loaded={app.loaded}
    undated={app.undated}
    tasks={app.tasks}
    onnewtask={() => (newItem = { day: app.today, task: true, undated: true })}
    onitemmenu={(e, item) => itemMenu(e, item)}
    onundated={() => app.projects().catch(() => {})}
    onschedule={(t, due) => app.moveTask(t, { ...taskInput(t), due, dueTime: null })}
    onpickdate={(t) => edit({ kind: "task", task: t })}
    eventColor={app.eventColor}
    calendarName={app.calendarName}
    projectName={(id) => app.projectsKnown.find((p) => p.id === id)?.name ?? ""}
    {menuOpen}
    bind:menuButton
    onnew={() => (newItem = { day: hasColumns(app.mode) ? app.cursor : app.today })}
    onstep={(delta, unit) => (unit === "week" ? app.stepMiniWeek(delta) : app.stepMiniMonth(delta))}
    ontoday={() => app.goToday()}
    onpick={(day) => showDay(day, dayMode)}
    onmonth={(month) => app.showMiniMonth(month)}
    onyear={(year) => (app.pickerYear = year)}
    onvisibleday={(day) => app.focusFromScroll(day)}
    onevent={(event, anchor) => (open = { kind: "event", event, anchor })}
    ontask={(t, anchor) => (open = { kind: "task", task: t, anchor })}
    ontoggle={(id) => app.toggleTask(id)}
    onmenu={(byKey) => {
      menuByKey = byKey;
      if (menuOpen) closeMenu();
      else menuOpen = true;
    }}
  />

  <main class="main">
    {#if page.name === "calendar"}
      <Toolbar
        {heading}
        mode={app.mode}
        topBar={prefs.topBar}
        {maximized}
        {native}
        bind:query
        bind:searchInput
        bind:searchBox
        searchActive={searchOpen}
        weather={weatherPill}
        bind:weatherButton
        onweather={() => toggleWeather(app.today, weatherButton)}
        onsearchfocus={openSearch}
        {onsearchkey}
        {onsearchblur}
        onstep={(delta) => (app.cursor = stepCursor(app.mode, app.cursor, delta))}
        ontoday={() => app.goToday()}
        onmode={(mode) => app.setMode(mode)}
        onwindow={windowAction}
      />
    {:else}
      <PageBar
        title={page.name === "guide"
          ? t(guideOf(page.service, page.account).heading)
          : page.name === "settings"
            ? t("Settings")
            : t("My calendars")}
        back={page.name === "guide" ? t("My calendars") : t("Calendar")}
        {maximized}
        {native}
        onback={goBack}
        onwindow={windowAction}
      />
    {/if}
    {#if app.status && page.name === "calendar"}
      <div class="status"><StatusBanner status={app.status} onclear={() => app.clearProblems()} /></div>
    {/if}
    {#each [app.error, app.loadError].filter(Boolean) as message (message)}
      <p class="error" role="alert">{message}</p>
    {/each}

    {#if page.name === "calendars"}
      <div class="scroll">
        <CalendarsPage
          accounts={app.accounts}
          change={(action) => app.changeAccounts(action)}
          fresh={justConnected}
          onguide={(service, account) => goTo({ name: "guide", service, account })}
        />
      </div>
    {:else if page.name === "settings"}
      <div class="scroll">
        <SettingsPage {source} today={app.today} events={app.events} calendars={app.writableCalendars} />
      </div>
    {:else if page.name === "guide"}
      {@const { service, account } = page}
      {#key `${service} ${account}`}
        <div class="scroll">
          <ServiceGuide
            {service}
            {account}
            onway={(other) => goTo({ name: "guide", service, account: other })}
            accounts={app.accounts}
            change={(action) => app.changeAccounts(action)}
            onfinish={() => {
              justConnected = service;
              goTo({ name: "calendars" });
            }}
          />
        </div>
      {/key}
    {:else}
      <section
        class="view"
        aria-label={title}
        onclickcapture={(e) => (clicked = { x: e.clientX, y: e.clientY, at: performance.now() })}
      >
        {#key app.mode}
        <div class="layer" in:zoom={{ leaving: false }} out:zoom={{ leaving: true }}>
        {#if hasColumns(app.mode)}
          {#key `${app.mode}${app.range.start.getTime()}`}
            <TimeGrid
              label={title}
              {days}
              today={app.today}
              {now}
              events={app.events}
              tasks={app.tasks}
              eventColor={app.eventColor}
              calendarName={app.calendarName}
              onfocusitem={focusItem}
              {focusDay}
              onleave={followKeys}
              onevent={(event, anchor) => (open = { kind: "event", event, anchor })}
              ontask={(t, anchor) => (open = { kind: "task", task: t, anchor })}
              ontoggle={(id) => app.toggleTask(id)}
              onslot={(day, atMinutes, untilMinutes) => (newItem = { day, atMinutes: atMinutes ?? undefined, untilMinutes })}
              canMove={app.canMove}
              onmove={move}
              onmenu={gridMenu}
              onhover={(at) => (hovered = at)}
              selectedId={selected?.id ?? null}
              onday={(day) => showDay(day)}
              weatherOf={(day) => dayWeather(weather.report?.forecast, day)}
              onweather={toggleWeather}
              weatherDay={open?.kind === "weather" && open.anchor !== weatherButton ? open.day : null}
              {picked}
            />
          {/key}
        {:else if app.mode === "month"}
          <MonthView
            label={title}
            month={app.cursor}
            today={app.today}
            {now}
            events={app.events}
            tasks={app.tasks}
            eventColor={app.eventColor}
            calendarName={app.calendarName}
            onfocusitem={focusItem}
            {focusDay}
            onleave={followKeys}
            ontoggle={(id) => app.toggleTask(id)}
            onevent={(event, anchor) => (open = { kind: "event", event, anchor })}
            ontask={(t, anchor) => (open = { kind: "task", task: t, anchor })}
            onpeek={(day, anchor) => (open = { kind: "day", day, anchor })}
            peeked={open?.kind === "day" ? open.day : null}
            onnew={(day) => {
              open = null;
              newItem = { day };
            }}
            onweek={(first) => showDay(first, "week")}
            canMove={app.canMove}
            onmove={move}
            onmenu={gridMenu}
            onhover={(at) => (hovered = at)}
            selectedId={selected?.id ?? null}
          />
        {:else if app.mode === "agenda"}
          <AgendaView
            label={title}
            {days}
            cursor={app.cursor}
            today={app.today}
            {now}
            itemsFor={app.itemsFor}
            eventColor={app.eventColor}
            calendarName={app.calendarName}
            projectName={(id) => app.projectsKnown.find((p) => p.id === id)?.name ?? ""}
            onevent={(event, anchor) => (open = { kind: "event", event, anchor })}
            ontask={(t, anchor) => (open = { kind: "task", task: t, anchor })}
            ontoggle={(id) => app.toggleTask(id)}
            onitemmenu={(e, item) => itemMenu(e, item)}
            onfocusitem={focusItem}
            onday={(day) => showDay(day)}
            onnew={(day) => (newItem = { day })}
          />
        {:else}
          <YearView
            year={app.cursor}
            today={app.today}
            events={app.events}
            tasks={app.tasks}
            calendars={app.calendars}
            onmonth={(month) => showDay(month, "month")}
            onday={(day) => showDay(day)}
          />
        {/if}
        </div>
        {/key}
      </section>
    {/if}
  </main>

  <SideMenu
    open={menuOpen}
    byKey={menuByKey}
    {app}
    {now}
    onclose={closeMenu}
    oncalendars={() => goTo({ name: "calendars" })}
    onsettings={() => goTo({ name: "settings" })}
    onprint={print}
    onexport={() => {
      closeMenu();
      exporting = true;
    }}
  />

</div>

{#if open?.kind === "event" && shownEvent}
  {@const event = shownEvent}
  {@const editable = app.canEdit(event.calendarId)}
  <Popover anchor={open.anchor} label={event.title} width={380} onclose={() => (open = null)}>
    {#key event.id}
    <ItemDetails
      kind="event"
      {event}
      calendarName={app.calendarName(event.calendarId)}
      color={app.eventColor(event)}
      onopenlink={(url) => app.openLink(url)}
      onshowday={(day) => showDay(day)}
      onclose={() => (open = null)}
      onedit={editable
        ? () => {
            editItem = { kind: "event", event };
            open = null;
          }
        : undefined}
      ondelete={editable
        ? async (scope, notify) => {
            await app.deleteEvent(event, scope, notify);
            open = null;
          }
        : undefined}
      onanswer={editable
        ? async (answer, scope) => {
            await app.answerEvent(event, answer, scope);
            if (answer === "declined") open = null; // declined events are not shown
          }
        : undefined}
      onduplicate={() => {
        open = null;
        app.copyTo({ kind: "event", event });
      }}
      onexport={() => exportEvent(event)}
    />
    {/key}
  </Popover>
{:else if open?.kind === "task" && task}
  {@const project = app.projectsKnown.find((p) => p.id === task.projectId)}
  {@const anchor = open.anchor}
  <Popover {anchor} label={task.content} width={380} onclose={() => (open = null)}>
    {#key task.id}
    <ItemDetails
      kind="task"
      {task}
      projectName={project?.name}
      projectColor={project?.color}
      ontoggle={(id) => app.toggleTask(id)}
      onshowday={(day) => showDay(day)}
      onclose={() => (open = null)}
      onopenlink={(url) => app.openLink(url)}
      onedit={isLocked(task) ? undefined : () => edit({ kind: "task", task })}
      ondelete={isLocked(task)
        ? undefined
        : async () => {
            await app.deleteTask(task.id);
            open = null;
          }}
      subtasks={app.subtasks(task.id)}
      parent={task.parentId ? app.findTask(task.parentId) : undefined}
      onaddsubtask={isLocked(task)
        ? undefined
        : async (content) => {
            const parent = { parentId: task.id, projectId: task.projectId ?? undefined };
            await app.createTask({ content, priority: 1, ...parent }, t("Subtask added"));
          }}
      onopentask={(t) => (open = { kind: "task", task: t, anchor })}
      onduplicate={isLocked(task)
        ? undefined
        : () => {
            open = null;
            app.copyTo({ kind: "task", task });
          }}
    />
    {/key}
  </Popover>
{/if}

{#if open?.kind === "day"}
  {@const { day, anchor } = open}
  <Popover {anchor} label={dayLabel(day, app.today)} width={320} onclose={() => (open = null)}>
    <DayCard
      {day}
      today={app.today}
      {now}
      events={app.events}
      tasks={app.tasks}
      eventColor={app.eventColor}
      onitem={(item) => (open = { ...item, anchor })}
      ontoggle={(id) => app.toggleTask(id)}
      onopenday={() => showDay(day)}
    />
  </Popover>
{/if}

{#if open?.kind === "weather" && weather.report}
  {@const { day, anchor } = open}
  {#key anchor}
    <Popover
      {anchor}
      label={t("Weather")}
      place={anchor === weatherButton ? "below" : "center"}
      width={424}
      onclose={() => (open = null)}
    >
      <WeatherPanel
        report={weather.report}
        {day}
        {now}
        events={app.events}
        eventColor={app.eventColor}
        search={(query) => weather.search(query)}
        oncity={(city) => weather.setCity(city)}
        onday={(to) => {
          showDay(to, dayMode);
          picked = to;
        }}
        onhelp={(topic) => app.openHelp(topic).catch((err: unknown) => (app.error = errorText(err)))}
      />
    </Popover>
  {/key}
{/if}

{#if showResults && searchBox}
  <Popover anchor={searchBox} label={t("Search results")} place="below" width={440} onclose={() => (searchOpen = false)}>
    <SearchPanel
      {query}
      {groups}
      counts={searchCounts}
      filter={searchFilter}
      {activeKey}
      searching={app.searching}
      unavailable={app.found?.unavailable ?? []}
      eventColor={app.eventColor}
      onfilter={(f) => {
        searchFilter = f;
        searchInput?.focus();
      }}
      onpick={(hit) => pickHit(hit)}
    />
  </Popover>
{/if}

{#if newItem}
  <Modal width={384} height={760} label={t("New event or task")} onclose={() => (newItem = null)}>
    <NewItemSheet
      day={newItem.day}
      atMinutes={newItem.atMinutes}
      untilMinutes={newItem.untilMinutes}
      startWith={newItem.task ? "task" : "event"}
      undated={newItem.undated}
      loadLabels={() => app.labels()}
      calendars={app.writableCalendars}
      loadProjects={() => app.projects()}
      searchPlaces={(query) => app.searchPlaces(query)}
      pickAttachments={() => app.pickAttachments()}
      planning={source}
      eventsIn={(range) => app.eventsIn(range)}
      photos={app.photos}
      onopenkeys={() => app.openHelp("claude_keys")}
      oncreateevent={async (input) => {
        await app.createEvent(input);
        if (app.mode !== "year") app.show(input.start);
      }}
      oncreatetask={async (input) => {
        await app.createTask(input);
        if (input.due && app.mode !== "year") app.show(input.due);
      }}
      onclose={() => (newItem = null)}
    />
  </Modal>
{/if}

{#if editItem}
  {@const editing = editItem}
  <Modal
    width={384}
    height={760}
    label={editing.kind === "event" ? t("Edit event") : t("Edit task")}
    onclose={() => (editItem = null)}
  >
    <NewItemSheet
      day={editing.kind === "event" ? editing.event.start : (editing.task.due ?? app.today)}
      {editing}
      calendars={app.writableCalendars}
      loadProjects={() => app.projects()}
      searchPlaces={(query) => app.searchPlaces(query)}
      pickAttachments={() => app.pickAttachments()}
      oncreateevent={async () => {}}
      oncreatetask={async () => {}}
      planning={source}
      eventsIn={(range) => app.eventsIn(range)}
      loadSeries={(id) => source.eventSeries(id)}
      loadLabels={() => app.labels()}
      onsaveevent={async (input, scope) => {
        if (editing.kind !== "event") return;
        await app.updateEvent(editing.event, input, scope);
        if (app.mode !== "year") app.show(input.start);
      }}
      onsavetask={async (input) => {
        if (editing.kind !== "task") return;
        await app.updateTask(editing.task, input);
        if (input.due && app.mode !== "year") app.show(input.due);
      }}
      onclose={() => (editItem = null)}
    />
  </Modal>
{/if}

{#if calendarFile}
  {@const file = calendarFile}
  {#key file.id}
    <Modal width={420} label={t("Add to calendar")} onclose={() => (calendarFile = null)}>
      <ImportSheet
        {file}
        calendars={app.writableCalendars}
        {source}
        onadded={(added, day) => {
          calendarFile = null;
          app.say(t`Added ${count(added, "event")}`);
          app.load(true);
          if (app.mode !== "year") app.show(day);
        }}
        onclose={() => (calendarFile = null)}
      />
    </Modal>
  {/key}
{/if}

{#if exporting}
  <Modal width={420} label={t("Export events")} onclose={() => (exporting = false)}>
    <ExportSheet
      calendars={app.calendars}
      shown={app.range}
      {title}
      cursor={app.cursor}
      today={app.today}
      {source}
      onsaved={(events) => {
        exporting = false;
        app.say(t`Exported ${count(events, "event")}`);
      }}
      onclose={() => (exporting = false)}
    />
  </Modal>
{/if}

{#if question}
  {@const { run, danger, ...asked } = question}
  <Modal width={360} label={question.title} onclose={() => (question = null)}>
    <div class="question">
      <ScopeChoice
        {...asked}
        {danger}
        onpick={async (scope, notify) => {
          await run(scope, notify);
          question = null;
        }}
        oncancel={() => (question = null)}
      />
    </div>
  </Modal>
{/if}

{#if menu}
  <ContextMenu {...menu} onclose={() => (menu = null)} />
{/if}

{#if app.notice}
  {#key app.notice.n}
    <Toast {...app.notice} onundo={() => step("undo")} onclose={() => (app.notice = null)} />
  {/key}
{/if}

<style>
  /* On <body>: the popovers and dialogs are outside .app and use the same colors. */
  :global(body.windar-app) {
    background: var(--main);
    color: var(--text);
  }
  .app {
    position: fixed;
    inset: 0;
    display: grid;
    grid-template-columns: 340px minmax(0, 1fr);
    background: var(--main);
    color: var(--text);
    font-size: 15px;
  }
  .main {
    position: relative;
    display: flex;
    flex-direction: column;
    min-width: 0;
    min-height: 0;
  }
  .question {
    max-height: calc(100vh - 48px);
    box-sizing: border-box;
    padding: 20px;
    border: 1px solid var(--edge);
    border-radius: 20px;
    background: var(--card);
    overflow-y: auto;
  }
  .status {
    padding: 8px 18px 0;
  }
  .error {
    margin: 8px 18px 0;
    padding: 8px 14px;
    border-radius: 10px;
    background: var(--error-bg);
    color: var(--error-text);
    font-size: 14px;
  }
  .scroll {
    flex: 1;
    min-height: 0;
    overflow-x: hidden;
    overflow-y: auto;
  }
  .view {
    position: relative;
    flex: 1;
    min-height: 0;
    overflow: hidden;
    container-type: inline-size;
  }
  .layer {
    position: absolute;
    inset: 0;
    background: var(--main);
  }
</style>
