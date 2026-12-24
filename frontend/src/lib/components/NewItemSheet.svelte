<script lang="ts">
import { addDays, differenceInMinutes, format, parse, startOfDay } from "date-fns";
import { onDestroy, tick } from "svelte";
import { draftSpan, overlaps, overlapText } from "../availability";
import { accountOf, alwaysEmails, canMove, serviceOf } from "../calendarAccounts";
import { timeText } from "../dates";
import { hasOwnColors } from "../eventColors";
import {
  ALERTS,
  alertLabel,
  defaultDraft,
  defaultTaskDraft,
  draftToEvent,
  draftToTask,
  type Editing,
  type EventDraft,
  eventToDraft,
  guestEmails,
  isEmail,
  lengthLabel,
  localTimeZone,
  repeatLabel,
  type TaskDraft,
  taskLengths,
  taskToDraft,
  withStart,
  zoneLabel,
} from "../eventDraft";
import { count, errorText, shortDate, t } from "../i18n";
import { type FillField, fillSteps, typed } from "../photoFill";
import { newEventCalendar } from "../prefs.svelte";
import { quickEvent, quickSummary, quickTask, readQuick } from "../quickText";
import { applyTemplate, toTemplate } from "../templates";
import type {
  Calendar,
  CalendarEvent,
  DataSource,
  DateRange,
  NewEventInput,
  NewTaskInput,
  PhotoReading,
  PhotoSource,
  PickedFile,
  Place,
  Priority,
  Project,
  Repeat,
  Scope,
  SeriesInfo,
} from "../types";
import { inZone } from "../zones";
import ScopeChoice from "./ScopeChoice.svelte";
import ChipsField from "./sheet/ChipsField.svelte";
import ClaudeKey from "./sheet/ClaudeKey.svelte";
import ColorRow from "./sheet/ColorRow.svelte";
import DatePicker from "./sheet/DatePicker.svelte";
import FindTimePage from "./sheet/FindTimePage.svelte";
import ListPicker from "./sheet/ListPicker.svelte";
import PageHeader from "./sheet/PageHeader.svelte";
import PickerChip from "./sheet/PickerChip.svelte";
import RepeatPicker from "./sheet/RepeatPicker.svelte";
import ScanCard from "./sheet/ScanCard.svelte";
import Switch from "./sheet/Switch.svelte";
import TaskRepeatPicker from "./sheet/TaskRepeatPicker.svelte";
import TemplatesPage from "./sheet/TemplatesPage.svelte";
import TimePicker from "./sheet/TimePicker.svelte";

type Mode = "event" | "task";
type Page =
  | "form"
  | "calendar"
  | "timeZone"
  | "repeat"
  | "alert"
  | "project"
  | "claude"
  | "scope"
  | "length"
  | "findTime"
  | "templates";

interface Props {
  day: Date;
  /** Start with the Todoist tab. */
  startWith?: Mode;
  /** ...without a date. */
  undated?: boolean;
  /** Start time in minutes after midnight (a click in the main window's time grid). */
  atMinutes?: number;
  /** A time span dragged in the grid. */
  untilMinutes?: number;
  /** Calendars the user can add events to. */
  calendars: Calendar[];
  loadProjects: () => Promise<Project[]>;
  searchPlaces: (query: string) => Promise<Place[]>;
  pickAttachments: () => Promise<PickedFile[]>;
  /** Filling in a new item from a photo; without it there is no scan button. */
  photos?: PhotoSource;
  onopenkeys?: () => Promise<void>;
  oncreateevent: (input: NewEventInput) => Promise<void>;
  oncreatetask: (input: NewTaskInput) => Promise<void>;
  onclose: () => void;
  /** Edit this event or task: the form starts filled in, and Save calls onsaveevent or onsavetask. */
  editing?: Editing;
  /** `scope`: which occurrences of a repeating event it is for. */
  onsaveevent?: (input: NewEventInput, scope: Scope) => Promise<void>;
  onsavetask?: (input: NewTaskInput) => Promise<void>;
  /** How the edited event's series repeats. */
  loadSeries?: (eventId: string) => Promise<SeriesInfo>;
  loadLabels?: () => Promise<string[]>;
  /** The user's events on some days: to warn of overlaps and to find free times. */
  eventsIn?: (range: DateRange) => Promise<CalendarEvent[]>;
  planning?: Pick<DataSource, "busyTimes" | "templates" | "saveTemplate" | "deleteTemplate">;
}

let {
  day,
  startWith = "event",
  undated = false,
  atMinutes,
  untilMinutes,
  calendars,
  loadProjects,
  searchPlaces,
  pickAttachments,
  photos,
  onopenkeys = async () => {},
  oncreateevent,
  oncreatetask,
  onclose,
  editing,
  onsaveevent,
  onsavetask,
  loadSeries,
  loadLabels = async () => [],
  eventsIn,
  planning,
}: Props = $props();

// The sheet is created fresh for each "+" click, so reading the props once is intended.
// svelte-ignore state_referenced_locally
let event: EventDraft = $state(
  editing?.kind === "event"
    ? eventToDraft(editing.event, localTimeZone())
    : defaultDraft(
        day,
        new Date(),
        newEventCalendar(calendars)?.id ?? "",
        localTimeZone(),
        atMinutes,
        untilMinutes,
      ),
);
// svelte-ignore state_referenced_locally
let task: TaskDraft = $state(
  editing?.kind === "task"
    ? taskToDraft(editing.task)
    : defaultTaskDraft(undated ? null : day, null, atMinutes, untilMinutes),
);

// svelte-ignore state_referenced_locally
let mode = $state<Mode>(editing?.kind ?? startWith);
// svelte-ignore state_referenced_locally
const editingSeries = editing?.kind === "event" && editing.event.recurring === true;
/** Which date or time picker is open under its row. */
type Field = "startDate" | "startTime" | "endDate" | "endTime" | "due" | "dueTime";
let openField = $state<Field | null>(null);
const toggle = (field: Field) => () => (openField = openField === field ? null : field);
let page = $state<Page>("form");
let error = $state<string | null>(null);
let saving = $state(false);

/** An invitation: only its organizer can change more than the alert. */
// svelte-ignore state_referenced_locally
const invitation = editing?.kind === "event" && editing.event.canModify === false;
/** How the edited event repeats now, once known. */
let series = $state<SeriesInfo | null>(null);
/** Shown and changed on the Repeat page. */
const repeat = $derived<Repeat | null>(
  event.recurrence === undefined ? (series?.repeat ?? null) : event.recurrence,
);
const repeatText = $derived.by(() => {
  if (event.recurrence !== undefined) return repeatLabel(event.recurrence, event.startDate);
  if (!series) return t("Repeats");
  return series.custom ? t("Custom") : repeatLabel(series.repeat, event.startDate);
});
/** What is typed in the Guests field but is no address yet. */
let guestTyped = $state("");
let notifyGuests = $state(true);
// svelte-ignore state_referenced_locally
const hadGuests = editing?.kind === "event" && guestEmails(editing.event).length > 0;
let labels = $state<string[]>([]);
/** The changes to a repeating event, waiting for "which events?". */
let toSave = $state.raw<NewEventInput | null>(null);

let projects = $state<Project[] | null>(null);
let projectError = $state<string | null>(null);

let places = $state<Place[] | null>(null);
let searching = $state(false);

const ZONES: string[] = Intl.supportedValuesOf?.("timeZone") ?? [localTimeZone()];
const PRIORITIES: { value: Priority; label: string; color: string; name: string }[] = [
  { value: 1, label: t("None|priority"), color: "var(--text)", name: t("No priority") },
  { value: 2, label: "!", color: "var(--low)", name: t("Low priority") },
  { value: 3, label: "!!", color: "var(--medium)", name: t("Medium priority") },
  { value: 4, label: "!!!", color: "var(--high)", name: t("High priority") },
];

/** The last photo chosen, and how reading it is going. */
interface Scan {
  preview: string;
  phase: "reading" | "filling" | "done" | "failed";
  error: string | null;
  moreItems: boolean;
}
let scan = $state<Scan | null>(null);
/** The photo dialog is being opened or is open. */
let choosing = $state(false);
/** Parts of the form just filled in: they glow for a moment. */
let glow = $state<FillField[]>([]);
/** The form as it was before the photo, for Undo. */
let beforeScan: { event: EventDraft; task: TaskDraft; mode: Mode } | null = null;
/** Changes when a scan starts, is cancelled or the sheet closes: older scans then stop. */
let scanRun = 0;
const scanning = $derived(scan?.phase === "reading" || scan?.phase === "filling");

/** The title as it was when its suggestion was used or refused. */
let settledTitle = $state("");
/** What the title says besides a name: a day, a time, a place. */
const quick = $derived.by(() => {
  if (editing || scan) return null;
  const { title } = mode === "event" ? event : task;
  return title === settledTitle ? null : readQuick(title, new Date(), mode);
});

function useQuick(): void {
  if (!quick) return;
  const now = new Date();
  if (mode === "event") Object.assign(event, quickEvent(event, quick, now));
  else Object.assign(task, quickTask(task, quick, now));
  settledTitle = mode === "event" ? event.title : task.title;
  glow = ["title", "start", "end", "repeat", "location"];
  setTimeout(() => (glow = []), 800);
}

/** Enter takes the suggestion first; the next one adds the item. */
function onTitleKey(e: KeyboardEvent): void {
  if (e.key !== "Enter" || !quick || e.isComposing) return;
  e.preventDefault();
  useQuick();
}

/** Other events at the same time. */
let clash = $state("");
$effect(() => {
  const span = mode === "event" && !invitation ? draftSpan(event) : null;
  clash = "";
  if (!span || !eventsIn) return;
  const except = editing?.kind === "event" ? editing.event : null;
  let current = true;
  const timer = setTimeout(() => {
    const days = { start: startOfDay(span.start), end: addDays(startOfDay(span.end), 1) };
    eventsIn(days)
      .then((events) => {
        if (current) clash = overlapText(overlaps(span, events, except));
      })
      .catch((err: unknown) => console.warn("overlaps failed", err));
  }, 250);
  return () => {
    current = false;
    clearTimeout(timer);
  };
});
/** How long the event is, to find a time for it. */
const eventMinutes = $derived.by(() => {
  const span = draftSpan(event);
  return span ? differenceInMinutes(span.end, span.start) : 60;
});

const canAdd = $derived(!saving && !scanning && (mode === "event" ? event.title : task.title).trim() !== "");
const calendar = $derived(calendars.find((c) => c.id === event.calendarId));
/** An event being changed can only go to calendars its service lets it move to. */
const choices = $derived.by(() => {
  if (editing?.kind !== "event") return calendars;
  const from = editing.event.calendarId;
  return calendars.filter((c) => canMove(from, c.id));
});
const service = $derived(event.calendarId ? serviceOf(event.calendarId) : "google");
const emailedBy = $derived(alwaysEmails(event.calendarId));
const project = $derived(projects?.find((p) => p.id === task.projectId) ?? projects?.find((p) => p.isInbox));

function dateLabel(value: string): string {
  const d = parse(value, "yyyy-MM-dd", new Date());
  return Number.isNaN(d.getTime()) ? "—" : shortDate(d);
}

function timeLabel(value: string): string {
  const d = parse(value, "HH:mm", new Date());
  return Number.isNaN(d.getTime()) ? "—" : timeText(d);
}

function switchMode(next: Mode): void {
  mode = next;
  error = null;
  if (next === "task") prepareTask();
}

/** What the task form needs from Todoist. */
function prepareTask(): void {
  if (projects === null) fetchProjects();
  // Without them the field still takes new ones.
  if (!labels.length)
    loadLabels()
      .then((list) => (labels = list))
      .catch((err: unknown) => console.warn("labels failed", err));
}

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

async function scanPhoto(): Promise<void> {
  if (!photos || choosing || scanning || saving) return;
  choosing = true;
  error = null;
  let photo: Awaited<ReturnType<PhotoSource["pick"]>>;
  try {
    if (!(await photos.connected())) {
      page = "claude";
      return;
    }
    photo = await photos.pick();
  } catch (err) {
    error = errorText(err);
    return;
  } finally {
    choosing = false;
  }
  if (!photo) return;

  const run = ++scanRun;
  openField = null;
  places = null;
  scan = { preview: photo.preview, phase: "reading", error: null, moreItems: false };
  try {
    const reading = await photos.read(photo.id);
    if (run === scanRun) await fillIn(reading, run);
  } catch (err) {
    if (run !== scanRun || !scan) return;
    scan.phase = "failed";
    scan.error = errorText(err);
  }
}

/** Fill in both tabs, showing it field by field in the one that fits. */
async function fillIn(reading: PhotoReading, run: number): Promise<void> {
  if (!scan) return;
  beforeScan = { event: $state.snapshot(event), task: $state.snapshot(task), mode };
  const steps = fillSteps(beforeScan.event, beforeScan.task, reading);
  const animated = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  scan.phase = "filling";
  scan.moreItems = reading.moreItems;
  if (mode !== reading.kind) {
    switchMode(reading.kind);
    if (animated) await pause(260);
  }
  for (const step of steps) {
    if (run !== scanRun) return;
    const visible = animated && step[reading.kind] !== undefined;
    if (visible) glow.push(step.field);
    if (visible && step.field === "title") {
      for (const title of typed(reading.title, 18)) {
        if (run !== scanRun) return;
        event.title = title;
        task.title = title;
        await pause(25);
      }
    }
    Object.assign(event, step.event);
    Object.assign(task, step.task);
    if (visible) await pause(160);
  }
  if (run !== scanRun || !scan) return;
  scan.phase = "done";
  await pause(800);
  if (run === scanRun) glow = [];
}

function cancelScan(): void {
  scanRun++;
  scan = null;
}

function undoScan(): void {
  cancelScan();
  glow = [];
  if (!beforeScan) return;
  ({ event, task } = beforeScan);
  switchMode(beforeScan.mode);
  beforeScan = null;
}

onDestroy(() => scanRun++);

async function fetchProjects(): Promise<void> {
  projectError = null;
  try {
    projects = await loadProjects();
    // The project picker names the Inbox null.
    const inbox = projects.find((p) => p.isInbox);
    if (inbox && task.projectId === inbox.id) task.projectId = null;
  } catch (err) {
    projectError = errorText(err);
  }
}

async function findPlaces(): Promise<void> {
  if (!event.location.trim() || searching) return;
  searching = true;
  try {
    places = await searchPlaces(event.location);
  } catch (err) {
    places = null;
    error = t`Location search failed: ${errorText(err)}`;
  } finally {
    searching = false;
  }
}

async function addAttachments(): Promise<void> {
  try {
    const picked = await pickAttachments();
    event.attachments = [...event.attachments, ...picked];
  } catch (err) {
    error = t`Could not add the file: ${errorText(err)}`;
  }
}

function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Without what the calendar's service cannot keep; the form hides those fields. */
function forService(input: NewEventInput): NewEventInput {
  if (service === "google") return { ...input, notifyGuests };
  const own = { ...input, notifyGuests: true, meet: false, attachments: [], colorId: undefined };
  return service === "icloud" && !editing ? { ...own, guests: [] } : own;
}

async function submit(e: SubmitEvent): Promise<void> {
  e.preventDefault();
  if (!canAdd) return;
  if (mode === "event" && service !== "icloud" && guestTyped.trim()) {
    error = t`“${guestTyped.trim()}” is not an email address`;
    return;
  }
  const original = editing?.kind === "event" ? editing.event : undefined;
  const result = mode === "event" ? draftToEvent(event, original) : draftToTask(task);
  if (!result.ok) {
    error = result.error;
    return;
  }
  const newEvent = mode === "event" ? forService(result.value as NewEventInput) : null;
  if (newEvent && editingSeries && !invitation) {
    toSave = newEvent;
    page = "scope";
    return;
  }
  saving = true;
  error = null;
  try {
    if (newEvent) await (editing ? onsaveevent?.(newEvent, "one") : oncreateevent(newEvent));
    else if (editing) {
      // An edited task moves to the Inbox only when told so by its id.
      const input = result.value as NewTaskInput;
      const inbox = projects?.find((p) => p.isInbox);
      await onsavetask?.({ ...input, projectId: input.projectId ?? inbox?.id });
    } else await oncreatetask(result.value as NewTaskInput);
    onclose();
  } catch (err) {
    const why = errorText(err);
    if (mode === "event")
      error = editing ? t`Could not save the event: ${why}` : t`Could not create the event: ${why}`;
    else error = editing ? t`Could not save the task: ${why}` : t`Could not create the task: ${why}`;
  } finally {
    saving = false;
  }
}

function onkeydown(e: KeyboardEvent): void {
  if (e.key !== "Escape") return;
  if (page !== "form") page = "form";
  else onclose();
  e.stopPropagation();
}

const heading = $derived(
  editing
    ? mode === "event"
      ? t("Edit event")
      : t("Edit task")
    : mode === "event"
      ? t("New event")
      : t("New task"),
);

// svelte-ignore state_referenced_locally
if (mode === "task") prepareTask();
// svelte-ignore state_referenced_locally
if (editing?.kind === "event" && editing.event.recurring)
  loadSeries?.(editing.event.id)
    .then((info) => (series = info))
    .catch((err: unknown) => console.warn("series failed", err));

let sheet: HTMLElement;
// Another page took away the button that had the focus: keep it inside, or Esc would close everything.
$effect(() => {
  void page;
  tick().then(() => {
    if (sheet && !sheet.contains(document.activeElement)) sheet.focus({ preventScroll: true });
  });
});

function focusOnMount(node: HTMLInputElement): void {
  node.focus();
}
</script>

<div class="sheet" role="dialog" aria-modal="true" aria-label={heading} tabindex="-1" bind:this={sheet} {onkeydown}>
  {#if page === "calendar"}
    <ListPicker
      title={t("Calendar")}
      options={choices.map((c) => ({
        value: c.id,
        label: c.name,
        color: c.color,
        detail: alwaysEmails(c.id) ?? (accountOf(c.id) === "google" ? undefined : "Google Calendar"),
      }))}
      selected={event.calendarId}
      message={calendars.length ? null : t("No calendar to add events to: connect Google Calendar first.")}
      onpick={(id) => {
        event.calendarId = id;
        page = "form";
      }}
      onback={() => (page = "form")}
    />
  {:else if page === "timeZone"}
    <ListPicker
      title={t("Time Zone")}
      searchable
      options={ZONES.map((z) => ({ value: z, label: zoneLabel(z), detail: z }))}
      selected={event.timeZone}
      onpick={(zone) => {
        event.timeZone = zone;
        page = "form";
      }}
      onback={() => (page = "form")}
    />
  {:else if page === "repeat" && mode === "event"}
    <RepeatPicker
      value={repeat}
      unknown={editingSeries && !series?.repeat ? (series?.custom ? t("Custom (as it is now)") : t("As it is now")) : null}
      kept={event.recurrence === undefined}
      onkeep={() => (event.recurrence = undefined)}
      start={event.startDate}
      onchange={(r) => (event.recurrence = r)}
      onback={() => (page = "form")}
    />
  {:else if page === "repeat"}
    <TaskRepeatPicker
      value={task.repeat}
      date={task.date}
      onpick={(r) => {
        task.repeat = r;
        page = "form";
      }}
      onback={() => (page = "form")}
    />
  {:else if page === "scope" && toSave}
    {@const input = toSave}
    <PageHeader title={t("Edit event")} onback={() => (page = "form")} />
    <div class="scope">
      <ScopeChoice
        title={t("Save the changes to which events?")}
        text={input.recurrence !== undefined ? t("How it repeats changes for more than one event.") : ""}
        scopes={input.recurrence !== undefined ? ["following", "all"] : ["one", "following", "all"]}
        action={t("Save")}
        onpick={async (scope) => {
          await onsaveevent?.(input, scope);
          onclose();
        }}
        oncancel={() => (page = "form")}
      />
    </div>
  {:else if page === "alert"}
    <ListPicker
      title={t("Alert")}
      options={ALERTS.map((a) => ({ value: a, label: alertLabel(a) }))}
      selected={event.alert}
      onpick={(a) => {
        event.alert = a;
        page = "form";
      }}
      onback={() => (page = "form")}
    />
  {:else if page === "length"}
    <ListPicker
      title={t("Duration")}
      options={taskLengths(task.minutes).map((m) => ({ value: m, label: lengthLabel(m) }))}
      selected={task.minutes}
      onpick={(m) => {
        task.minutes = m;
        page = "form";
      }}
      onback={() => (page = "form")}
    />
  {:else if page === "findTime" && planning && eventsIn}
    <FindTimePage
      minutes={eventMinutes}
      guests={event.guests}
      except={editing?.kind === "event" ? editing.event : null}
      {eventsIn}
      busyGuests={(emails, range) => planning.busyTimes(emails, range)}
      onpick={(start) => {
        const wall = event.timeZone === localTimeZone() ? start : inZone(start, event.timeZone);
        event = withStart(event, format(wall, "yyyy-MM-dd"), format(wall, "HH:mm"));
        page = "form";
      }}
      onback={() => (page = "form")}
    />
  {:else if page === "templates" && planning}
    <TemplatesPage
      title={event.title}
      {calendars}
      load={() => planning.templates()}
      onsave={(name) => planning.saveTemplate(toTemplate($state.snapshot(event), name, $state.snapshot(repeat)))}
      ondelete={(id) => planning.deleteTemplate(id)}
      onpick={editing
        ? undefined
        : (template) => {
            Object.assign(event, applyTemplate(event, template, calendars, atMinutes !== undefined));
            settledTitle = event.title;
            page = "form";
          }}
      onback={() => (page = "form")}
    />
  {:else if page === "project"}
    <ListPicker
      title={t("Project")}
      options={(projects ?? []).map((p) => ({ value: p.isInbox ? null : p.id, label: p.name, color: p.color }))}
      selected={task.projectId}
      message={projectError ?? (projects ? null : t("Loading projects…"))}
      onpick={(id) => {
        task.projectId = id;
        page = "form";
      }}
      onback={() => (page = "form")}
    />
  {:else if page === "claude" && photos}
    <ClaudeKey
      {photos}
      {onopenkeys}
      onconnected={() => {
        page = "form";
        scanPhoto();
      }}
      onback={() => (page = "form")}
    />
  {:else}
    <form onsubmit={submit} oninput={() => (error = null)} novalidate>
      <header>
        <button type="button" class="round" aria-label={t("Close")} onclick={onclose}>
          <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5 5l10 10M15 5 5 15" /></svg>
        </button>
        <h3 class="pywebview-drag-region" title={t("Drag to move")}>{heading}</h3>
        {#if photos && !editing}
        <button
          type="button"
          class="round"
          class:scanning
          aria-label={t("Fill in from a photo")}
          title={t("Fill in from a photo")}
          disabled={choosing || scanning || saving}
          onclick={scanPhoto}
        >
          <svg viewBox="0 0 20 20" aria-hidden="true">
            <path d="M3 7V5a2 2 0 0 1 2-2h2M13 3h2a2 2 0 0 1 2 2v2M17 13v2a2 2 0 0 1-2 2h-2M7 17H5a2 2 0 0 1-2-2v-2" />
            <rect x="7.5" y="7.5" width="5" height="5" rx="1" />
          </svg>
        </button>
        {/if}
        <button type="submit" class="add" disabled={!canAdd}>
          {editing ? (saving ? t("Saving…") : t("Save")) : saving ? t("Adding…") : t("Add")}
        </button>
      </header>

      {#if !editing}
      <div class="segmented" class:right={mode === "task"} role="tablist" aria-label={t("Item type")} inert={scanning}>
        <button type="button" role="tab" aria-selected={mode === "event"} onclick={() => switchMode("event")}>
          <svg viewBox="0 0 20 20" aria-hidden="true"><rect x="3" y="4" width="14" height="13" rx="2.5" /><path d="M3 8h14" /></svg>
          {t("Calendar")}
        </button>
        <button type="button" role="tab" aria-selected={mode === "task"} onclick={() => switchMode("task")}>
          <svg viewBox="0 0 20 20" aria-hidden="true"><path d="m4 10.5 4 4 8-9" /></svg>
          Todoist
        </button>
      </div>
      {/if}

      {#if scan}
        <ScanCard
          {...scan}
          oncancel={cancelScan}
          onundo={undoScan}
          onkey={() => {
            cancelScan();
            page = "claude";
          }}
        />
      {/if}

      <div class="fields" class:reading={scan?.phase === "reading"} inert={scanning}>
      {#if mode === "event" && invitation}
        <p class="hint">{t("This is an invitation: only its organizer can change more than your alert.")}</p>
        <div class="group">
          <button type="button" class="row link" onclick={() => (page = "alert")}>
            <span>{t("Alert")}</span>
            <span class="value">{alertLabel(event.alert)}{@render chevron()}</span>
          </button>
        </div>
      {:else if mode === "event"}
        <div class="group">
          <input class="text" class:filled={glow.includes("title")} placeholder={t("Title")} aria-label={t("Title")} bind:value={event.title} use:focusOnMount onkeydown={onTitleKey} />
          {@render suggestion()}
          <div class="line" class:filled={glow.includes("location")}>
            <input
              class="text"
              placeholder={t("Location")}
              aria-label={t("Location")}
              bind:value={event.location}
              oninput={() => (places = null)}
              onkeydown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  findPlaces();
                }
              }}
            />
            <button type="button" class="lens" aria-label={t("Search location")} disabled={searching} onclick={findPlaces}>
              <svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5" /><path d="m12.5 12.5 4 4" /></svg>
            </button>
          </div>
          {#if searching}
            <p class="hint">{t("Searching…")}</p>
          {:else if places}
            {#if places.length === 0}
              <p class="hint">{t("No places found")}</p>
            {/if}
            {#each places as place (place.address)}
              <button
                type="button"
                class="place"
                onclick={() => {
                  event.location = place.address;
                  places = null;
                }}
              >
                <span class="place-name">{place.name}</span>
                <span class="place-address">{place.address}</span>
              </button>
            {/each}
          {/if}
        </div>

        <div class="group">
          <div class="row">
            <span>{t("All day")}</span>
            <Switch bind:checked={event.allDay} label={t("All day")} />
          </div>
          <div class="row" class:filled={glow.includes("start")}>
            <span>{t("Starts")}</span>
            <span class="chips">
              <PickerChip
                ariaLabel={t("Start date")}
                label={dateLabel(event.startDate)}
                active={openField === "startDate"}
                ontoggle={toggle("startDate")}
              />
              {#if !event.allDay}
                <PickerChip
                  ariaLabel={t("Start time")}
                  label={timeLabel(event.startTime)}
                  active={openField === "startTime"}
                  ontoggle={toggle("startTime")}
                />
              {/if}
            </span>
          </div>
          {#if openField === "startDate"}
            <DatePicker
              value={event.startDate}
              onpick={(v) => {
                event = withStart(event, v, event.startTime);
                openField = null;
              }}
            />
          {:else if openField === "startTime" && !event.allDay}
            <TimePicker value={event.startTime} onpick={(v) => (event = withStart(event, event.startDate, v))} />
          {/if}
          <div class="row" class:filled={glow.includes("end")}>
            <span>{t("Ends")}</span>
            <span class="chips">
              <PickerChip
                ariaLabel={t("End date")}
                label={dateLabel(event.endDate)}
                active={openField === "endDate"}
                ontoggle={toggle("endDate")}
              />
              {#if !event.allDay}
                <PickerChip
                  ariaLabel={t("End time")}
                  label={timeLabel(event.endTime)}
                  active={openField === "endTime"}
                  ontoggle={toggle("endTime")}
                />
              {/if}
            </span>
          </div>
          {#if openField === "endDate"}
            <DatePicker
              value={event.endDate}
              onpick={(v) => {
                event.endDate = v;
                openField = null;
              }}
            />
          {:else if openField === "endTime" && !event.allDay}
            <TimePicker value={event.endTime} onpick={(v) => (event.endTime = v)} />
          {/if}
          {#if clash}
            <p class="hint clash" role="status">
              <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 3 18 17H2zM10 8v4M10 14.5v.1" /></svg>
              {clash}
            </p>
          {/if}
          {#if !event.allDay && planning && eventsIn}
            <button type="button" class="row link" onclick={() => (page = "findTime")}>
              <span>{t("Find a time")}</span>
              <span class="value">{@render chevron()}</span>
            </button>
          {/if}
          {#if !event.allDay}
            <button type="button" class="row link" onclick={() => (page = "timeZone")}>
              <span>{t("Time zone")}</span>
              <span class="value">{zoneLabel(event.timeZone)}{@render chevron()}</span>
            </button>
          {/if}
        </div>

        <div class="group">
          <button type="button" class="row link" onclick={() => (page = "calendar")}>
            <span>{t("Calendar")}</span>
            <span class="value">
              {#if calendar}<span class="dot" style:background={calendar.color}></span>{calendar.name}{:else}{t("None")}{/if}
              {@render chevron()}
            </span>
          </button>
          {#if calendar && hasOwnColors(calendar.id)}
            <ColorRow value={event.colorId} calendarColor={calendar.color} onpick={(id) => (event.colorId = id)} />
          {/if}
        </div>

        {#if service !== "icloud" || hadGuests}
        <div class="group">
          {#if service !== "icloud"}
            <ChipsField
              values={event.guests}
              placeholder={event.guests.length ? t("Add another guest") : t("Guests: email addresses")}
              label={t("Guests")}
              check={(text) => (isEmail(text) ? null : t`“${text}” is not an email address`)}
              bind:typed={guestTyped}
              onchange={(guests) => (event.guests = guests)}
            />
          {/if}
          {#if emailedBy && (event.guests.length || hadGuests)}
            <div class="row"><span class="cut">{t`${emailedBy} emails the guests about every change.`}</span></div>
          {:else if event.guests.length || hadGuests}
            <div class="row">
              <span>{t("Email the guests")}</span>
              <Switch bind:checked={notifyGuests} label={t("Email the guests")} />
            </div>
          {/if}
          {#if service === "google"}
            <div class="row">
              <span>{t("Google Meet link")}</span>
              <Switch bind:checked={event.meet} label={t("Google Meet link")} />
            </div>
          {/if}
        </div>
        {/if}

        <div class="group">
          <button
            type="button"
            class="row link"
            class:filled={glow.includes("repeat")}
            onclick={() => (page = "repeat")}
          >
            <span>{t("Repeat")}</span>
            <span class="value"><span class="cut">{repeatText}</span>{@render chevron()}</span>
          </button>
          <button type="button" class="row link" onclick={() => (page = "alert")}>
            <span>{t("Alert")}</span>
            <span class="value">{alertLabel(event.alert)}{@render chevron()}</span>
          </button>
          {#if !editing && service === "google"}
          <button type="button" class="row link" onclick={addAttachments}>
            <span>{t("Attachments")}</span>
            <span class="value">
              {event.attachments.length ? count(event.attachments.length, "file") : t("None")}
              {@render chevron()}
            </span>
          </button>
          {#each event.attachments as file (file.id)}
            <div class="row file">
              <span class="file-name">{file.name}</span>
              <span class="value">
                {fileSize(file.size)}
                <button
                  type="button"
                  class="remove"
                  aria-label={t`Remove ${file.name}`}
                  onclick={() => (event.attachments = event.attachments.filter((f) => f.id !== file.id))}
                >
                  <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M6 6l8 8M14 6l-8 8" /></svg>
                </button>
              </span>
            </div>
          {/each}
          {/if}
        </div>

        {#if planning}
          <div class="group">
            <button type="button" class="row link" onclick={() => (page = "templates")}>
              <span>{editing ? t("Save as a template") : t("Templates")}</span>
              <span class="value">{@render chevron()}</span>
            </button>
          </div>
        {/if}

        <div class="group notes" class:filled={glow.includes("notes")}>
          <textarea placeholder={t("Notes")} aria-label={t("Notes")} bind:value={event.notes}></textarea>
        </div>
      {:else}
        <div class="group">
          <input class="text" class:filled={glow.includes("title")} placeholder={t("Title")} aria-label={t("Title")} bind:value={task.title} use:focusOnMount onkeydown={onTitleKey} />
          {@render suggestion()}
        </div>

        <div class="group">
          <div class="row" class:filled={glow.includes("start")}>
            <span>{t("Date")}</span>
            <span class="chips">
            <PickerChip
              ariaLabel={t("Due date")}
              label={task.date ? dateLabel(task.date) : t("No date")}
              active={openField === "due"}
              ontoggle={toggle("due")}
            >
              {#snippet icon()}
                <svg class="chip-icon" viewBox="0 0 20 20" aria-hidden="true"><rect x="3" y="4" width="14" height="13" rx="2.5" /><path d="M3 8h14" /></svg>
              {/snippet}
            </PickerChip>
            {#if task.date}
              {@render clear(t("Remove the date"), () => {
                task.date = "";
                openField = null;
              })}
            {/if}
            </span>
          </div>
          {#if openField === "due"}
            <DatePicker
              value={task.date || format(day, "yyyy-MM-dd")}
              onpick={(v) => {
                task.date = v;
                openField = null;
              }}
            />
          {/if}
          {#if task.date}
            <div class="row">
              <span>{t("Time")}</span>
              <span class="chips">
                <PickerChip
                  ariaLabel={t("Due time")}
                  label={task.time ? timeLabel(task.time) : t("No time")}
                  active={openField === "dueTime"}
                  ontoggle={() => {
                    if (!task.time) task.time = "09:00";
                    toggle("dueTime")();
                  }}
                />
                {#if task.time}
                  {@render clear(t("Remove the time"), () => {
                    task.time = "";
                    openField = null;
                  })}
                {/if}
              </span>
            </div>
            {#if openField === "dueTime"}
              <TimePicker value={task.time} onpick={(v) => (task.time = v)} />
            {/if}
            {#if task.time}
              <button type="button" class="row link" onclick={() => (page = "length")}>
                <span>{t("Duration")}</span>
                <span class="value">{lengthLabel(task.minutes)}{@render chevron()}</span>
              </button>
            {/if}
            <button type="button" class="row link" onclick={() => (page = "repeat")}>
              <span>{t("Repeat")}</span>
              <span class="value"><span class="cut">{task.repeat || t("Never")}</span>{@render chevron()}</span>
            </button>
          {/if}
        </div>

        <div class="group">
          <div class="row">
            <span>{t("Priority")}</span>
            <div class="priorities" role="radiogroup" aria-label={t("Priority")}>
              {#each PRIORITIES as p (p.value)}
                <button
                  type="button"
                  role="radio"
                  aria-checked={task.priority === p.value}
                  aria-label={t(p.name)}
                  style:color={p.color}
                  onclick={() => (task.priority = p.value)}
                >
                  {t(p.label)}
                </button>
              {/each}
            </div>
          </div>
          <button type="button" class="row link" onclick={() => (page = "project")}>
            <span>{t("Project")}</span>
            <span class="value">
              {#if project}<span class="dot" style:background={project.color}></span>{project.name}{:else}{t("Inbox")}{/if}
              {@render chevron()}
            </span>
          </button>
        </div>

        <div class="group">
          <ChipsField
            values={task.labels}
            placeholder={task.labels.length ? t("Add another label") : t("Labels")}
            label={t("Labels")}
            suggestions={labels}
            onchange={(list) => (task.labels = list)}
          />
        </div>

        <div class="group notes tall" class:filled={glow.includes("notes")}>
          <textarea placeholder={t("Notes")} aria-label={t("Notes")} bind:value={task.notes}></textarea>
        </div>
      {/if}
      </div>

      {#if error}
        <p class="error" role="alert">{error}</p>
      {/if}
    </form>
  {/if}
</div>

{#snippet suggestion()}
  {#if quick}
    <div class="quick">
      <button type="button" class="use" onclick={useQuick}>
        <span class="quick-title">{quick.title}</span>
        <span class="quick-when">{quickSummary(quick, mode)}</span>
      </button>
      <kbd>{t("Enter")}</kbd>
      {@render clear(t("Keep the title as it is"), () => {
        settledTitle = mode === "event" ? event.title : task.title;
      })}
    </div>
  {/if}
{/snippet}

{#snippet clear(label: string, action: () => void)}
  <button type="button" class="remove" aria-label={label} title={label} onclick={action}>
    <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M6 6l8 8M14 6l-8 8" /></svg>
  </button>
{/snippet}

{#snippet chevron()}
  <svg class="chevron" viewBox="0 0 12 20" aria-hidden="true"><path d="m3 4 6 6-6 6" /></svg>
{/snippet}

<style>
  .sheet {
    position: absolute;
    inset: 0;
    z-index: 5;
    display: flex;
    flex-direction: column;
    padding: 16px;
    box-sizing: border-box;
    border-radius: 28px;
    background: var(--sheet);
    border: 1px solid color-mix(in srgb, var(--text) 8%, transparent);
    color: var(--text);
    outline: none; /* it has the focus only to keep it inside */
    overflow-y: auto;
    animation: rise 160ms ease-out;
  }
  /* Keeps the scrollbar out of the rounded corners. */
  .sheet::-webkit-scrollbar-track {
    margin: 28px 0;
  }
  @keyframes rise {
    from {
      opacity: 0;
      transform: translateY(8px);
    }
  }
  form {
    display: flex;
    flex-direction: column;
    gap: 12px;
    flex: 1;
  }

  header {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  h3 {
    flex: 1;
    margin: 0;
    font-size: 17px;
    font-weight: 700;
  }
  .round {
    display: grid;
    place-items: center;
    width: 34px;
    height: 34px;
    flex-shrink: 0;
    border-radius: 50%;
    background: var(--sheet-card);
  }
  .round:hover {
    background: var(--sheet-2);
  }
  .round svg {
    width: 15px;
    height: 15px;
    fill: none;
    stroke: var(--text);
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .round:disabled {
    background: var(--sheet-card);
  }
  .round:disabled svg {
    stroke: var(--off-text);
  }
  .round.scanning svg {
    stroke: var(--color-blue);
  }
  .add {
    height: 34px;
    padding: 0 18px;
    border-radius: 17px;
    background: var(--color-blue);
    color: var(--on-accent);
    font-size: 14px;
    font-weight: 600;
  }
  .add:disabled {
    background: var(--sheet-card);
    color: var(--off-text);
  }

  .segmented {
    position: relative;
    display: grid;
    grid-template-columns: 1fr 1fr;
    padding: 3px;
    border-radius: 14px;
    background: light-dark(#e3e3e9, #2c2c2e);
  }
  /* The white pill slides to the selected tab. */
  .segmented::before {
    content: "";
    position: absolute;
    top: 3px;
    bottom: 3px;
    left: 3px;
    width: calc(50% - 3px);
    border-radius: 11px;
    background: white;
    transition: transform 240ms cubic-bezier(0.3, 0.9, 0.3, 1);
  }
  .segmented.right::before {
    transform: translateX(100%);
  }
  .segmented button {
    position: relative;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    height: 30px;
    border-radius: 11px;
    color: var(--text-soft);
    font-size: 13.5px;
    font-weight: 600;
    transition: color 160ms;
  }
  .segmented button[aria-selected="true"] {
    color: black;
  }
  .segmented svg,
  .chip-icon {
    width: 13px;
    height: 13px;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.8;
    stroke-linecap: round;
    stroke-linejoin: round;
  }

  .fields {
    display: contents;
  }
  .fields.reading .group {
    animation: wait 1.3s ease-in-out infinite alternate;
  }
  @keyframes wait {
    to {
      opacity: 0.5;
    }
  }
  .filled {
    animation: fill-in 800ms ease-out;
  }
  @keyframes fill-in {
    from {
      background-color: rgb(61 142 245 / 0.45);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .fields.reading .group,
    .filled {
      animation: none;
    }
    .segmented::before {
      transition: none;
    }
  }

  .group {
    display: flex;
    flex-direction: column;
    border-radius: 14px;
    background: var(--sheet-card);
    overflow: hidden;
  }
  .group > * + * {
    border-top: 1px solid color-mix(in srgb, var(--text) 7%, transparent);
  }

  .text {
    box-sizing: border-box;
    width: 100%;
    height: 42px;
    padding: 0 14px;
    border: 0;
    background: transparent;
    color: var(--text);
    font: inherit;
    font-size: 14px;
    outline: none;
    user-select: text;
  }
  .text::placeholder,
  textarea::placeholder {
    color: var(--off-text);
  }
  .line {
    display: flex;
    align-items: center;
    padding-right: 8px;
  }
  .lens {
    display: grid;
    place-items: center;
    width: 28px;
    height: 28px;
    flex-shrink: 0;
    border-radius: 50%;
    background: var(--sheet-2);
  }
  .lens svg {
    width: 14px;
    height: 14px;
    fill: none;
    stroke: var(--text);
    stroke-width: 2;
    stroke-linecap: round;
  }
  .quick {
    display: flex;
    align-items: center;
    gap: 8px;
    padding-right: 10px;
    background: color-mix(in srgb, var(--color-blue) 12%, transparent);
  }
  .use {
    display: flex;
    flex: 1;
    flex-direction: column;
    gap: 1px;
    min-width: 0;
    padding: 8px 0 8px 14px;
    text-align: left;
  }
  .quick-title,
  .quick-when {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .quick-title {
    font-size: 13.5px;
    font-weight: 600;
  }
  .quick-when {
    color: var(--color-muted);
    font-size: 12.5px;
  }
  kbd {
    padding: 2px 6px;
    border-radius: 5px;
    background: var(--sheet-2);
    color: var(--color-muted);
    font: inherit;
    font-size: 11px;
  }
  .clash {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .clash svg {
    width: 15px;
    height: 15px;
    flex-shrink: 0;
    fill: none;
    stroke: var(--medium);
    stroke-width: 1.8;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .hint {
    margin: 0;
    padding: 10px 14px;
    color: var(--color-muted);
    font-size: 13px;
  }
  .place {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 2px;
    padding: 8px 14px;
    text-align: left;
  }
  .place:hover {
    background: color-mix(in srgb, var(--text) 5%, transparent);
  }
  .place-name {
    font-size: 13.5px;
    font-weight: 600;
  }
  .place-address {
    color: var(--color-muted);
    font-size: 12px;
  }

  .row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    min-height: 44px;
    padding: 0 14px;
    font-size: 14px;
    text-align: left;
  }
  .row.link:hover {
    background: color-mix(in srgb, var(--text) 5%, transparent);
  }
  .cut {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .scope {
    margin-top: 16px;
  }
  .chips {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .value {
    display: flex;
    align-items: center;
    gap: 6px;
    min-width: 0;
    color: var(--color-muted);
    white-space: nowrap;
  }
  .chevron {
    width: 7px;
    height: 12px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2.2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .dot {
    width: 9px;
    height: 9px;
    border-radius: 50%;
  }
  .file {
    min-height: 36px;
    font-size: 13px;
  }
  .file-name {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .remove {
    display: grid;
    place-items: center;
    width: 22px;
    height: 22px;
    border-radius: 50%;
  }
  .remove:hover {
    background: color-mix(in srgb, var(--text) 10%, transparent);
  }
  .remove svg {
    width: 12px;
    height: 12px;
    stroke: var(--text);
    stroke-width: 2;
    stroke-linecap: round;
  }

  .priorities {
    display: flex;
    padding: 2px;
    border-radius: 9px;
    background: var(--sheet);
  }
  .priorities button {
    min-width: 40px;
    height: 26px;
    padding: 0 8px;
    border-radius: 7px;
    font-size: 13px;
    font-weight: 800;
    letter-spacing: -0.05em;
  }
  .priorities button[aria-checked="true"] {
    background: var(--sheet-3);
  }

  .notes {
    flex: 1;
    min-height: 84px;
  }
  .notes.tall {
    min-height: 140px;
  }
  textarea {
    flex: 1;
    box-sizing: border-box;
    width: 100%;
    padding: 12px 14px;
    border: 0;
    resize: none;
    background: transparent;
    color: var(--text);
    font: inherit;
    font-size: 14px;
    outline: none;
    user-select: text;
  }

  .error {
    margin: 0;
    color: var(--error);
    font-size: 13px;
  }
</style>
