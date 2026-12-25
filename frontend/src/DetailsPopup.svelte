<script lang="ts">
import { addDays, parse } from "date-fns";
import { onMount } from "svelte";
import ItemDetails from "./lib/components/app/ItemDetails.svelte";
import NewItemSheet from "./lib/components/NewItemSheet.svelte";
import { eventInput, taskInput } from "./lib/eventDraft";
import { isLocked } from "./lib/github";
import { errorText, t } from "./lib/i18n";
import { listenToSettings } from "./lib/prefs.svelte";
import { watchShape } from "./lib/shape";
import type { Answer, Calendar, CalendarEvent, DataSource, Project, Scope, Task } from "./lib/types";

/** The floating window the widget opens on a click: the details of one event or task, as in the app. */
interface Props {
  kind: "event" | "task";
  id: string;
  /** yyyy-MM-dd: the agenda day the item was clicked on. */
  day: string;
  native: boolean;
  source: DataSource;
}

let { kind, id, day, native, source }: Props = $props();

const FALLBACK_COLOR = "#8e8e93";
const EDIT_HEIGHT = 760;

let event = $state<CalendarEvent | null>(null);
let task = $state<Task | null>(null);
let calendar = $state<Calendar | null>(null);
let calendars = $state<Calendar[]>([]);
let projects = $state<Project[]>([]);
/** Every open task: for the subtasks and the parent of this one. */
let allTasks = $state<Task[]>([]);
/** The edit form replaces the details in this window. */
let editing = $state(false);
let error = $state<string | null>(null);
const project = $derived(projects.find((p) => p.id === task?.projectId));
let root: HTMLElement;
let content = $state<HTMLElement | null>(null);

async function find(): Promise<void> {
  const start = parse(day, "yyyy-MM-dd", new Date());
  if (Number.isNaN(start.getTime())) {
    error = t("This item is no longer available.");
    return;
  }
  try {
    const data = await source.load({ start, end: addDays(start, 1) });
    calendars = data.calendars;
    if (kind === "event") {
      event = data.events.find((e) => e.id === id) ?? null;
      calendar = data.calendars.find((c) => c.id === event?.calendarId) ?? null;
    } else {
      // Overdue tasks are listed under today: look among every task the load returned.
      allTasks = [...data.tasks, ...data.undated];
      task = allTasks.find((t) => t.id === id) ?? null;
      if (task && !isLocked(task)) loadProjects().catch(() => {});
    }
    if (!event && !task) error = t("This item is no longer available.");
  } catch (err) {
    error = errorText(err);
  }
}

let projectList: Promise<Project[]> | null = null;

function loadProjects(): Promise<Project[]> {
  projectList ??= source.todoistProjects().then((list) => (projects = list));
  return projectList;
}

/** The edit form is taller than the details: grow the window first (the margin is see-through). */
async function startEditing(): Promise<void> {
  try {
    await source.growWindow?.(EDIT_HEIGHT + 12);
  } catch (err) {
    console.error("Could not make the window taller", err);
  }
  editing = true;
}

async function deleteEvent(scope: Scope, notify: boolean): Promise<void> {
  if (!event) return;
  await source.deleteEvent(event.id, scope, notify);
  close();
}

async function answer(given: Answer, scope: Scope): Promise<void> {
  if (!event) return;
  await source.answerEvent(event.id, given, scope);
  if (given === "declined") return close(); // declined events are not shown
  event.responseStatus = given;
}

/** A copy at the same time, which neither repeats nor invites anybody. */
async function duplicate(): Promise<void> {
  try {
    if (event) await source.createEvent(eventInput(event));
    else if (task) await source.createTask({ ...taskInput(task), parentId: task.parentId ?? undefined });
    close();
  } catch (err) {
    error = t`Could not duplicate it: ${errorText(err)}`;
  }
}

async function addSubtask(content: string): Promise<void> {
  if (!task) return;
  const parent = { parentId: task.id, projectId: task.projectId ?? undefined };
  allTasks.push(await source.createTask({ content, priority: 1, ...parent }));
}

async function deleteTask(): Promise<void> {
  if (!task) return;
  await source.deleteTask(task.id);
  close();
}

function close(): void {
  if (source.closeWindow) source.closeWindow().catch(() => window.close());
  else window.close();
}

/** "Show day": the main window on that day. */
function showDay(d: Date): void {
  source.openMainWindow?.(d).catch(() => {});
  close();
}

function openLink(url: string): void {
  if (source.openLink) source.openLink(url).catch((err: unknown) => (error = String(err)));
  else window.open(url, "_blank", "noopener");
}

async function toggle(taskId: string): Promise<void> {
  const toggled = task?.id === taskId ? task : allTasks.find((t) => t.id === taskId);
  if (!toggled) return;
  const next = !toggled.completed;
  try {
    await source.setTaskCompleted(taskId, next);
    toggled.completed = next;
  } catch (err) {
    error = t`Could not update the task: ${errorText(err)}`;
  }
}

function onkeydown(e: KeyboardEvent): void {
  if (e.key === "Escape" && !editing) close();
}

/** The window starts short: once the card's real height is known, make the window that tall. Python
 * moves it up as needed to keep it on screen; a card taller than the screen scrolls inside. */
$effect(() => {
  const el = content;
  if (!el || !native || editing) return;
  const fit = new ResizeObserver(() => {
    // 2 px of card border, 12 px of see-through margin for the shadow.
    source
      .growWindow?.(Math.ceil(el.offsetHeight) + 14)
      .catch((err: unknown) => console.error("Could not make the window taller", err));
  });
  fit.observe(el);
  return () => fit.disconnect();
});

onMount(() => {
  document.body.classList.add("windar-app");
  listenToSettings(source);
  find();
  const stopShape = native ? watchShape(root, (rects) => source.setShape?.(rects)) : () => {};
  // Like a popover: a click anywhere else (the window loses focus) closes it.
  const onblur = () => native && close();
  window.addEventListener("blur", onblur);
  return () => {
    stopShape();
    window.removeEventListener("blur", onblur);
  };
});
</script>

<svelte:window {onkeydown} />

<main class="popup" bind:this={root}>
  {#if editing && (event || task)}
    <section class="edit" data-shape aria-label={t("Edit")}>
      <NewItemSheet
        day={event ? event.start : (task?.due ?? new Date())}
        editing={event ? { kind: "event", event } : { kind: "task", task: task as Task }}
        calendars={calendars.filter((c) => c.canWrite)}
        {loadProjects}
        searchPlaces={(query) => source.searchPlaces(query)}
        pickAttachments={() => source.pickAttachments()}
        oncreateevent={async () => {}}
        oncreatetask={async () => {}}
        planning={source}
        eventsIn={async (range) => (await source.load(range)).events}
        loadSeries={(eventId) => source.eventSeries(eventId)}
        loadLabels={() => source.todoistLabels()}
        onsaveevent={async (input, scope) => {
          if (event) await source.updateEvent(event, input, scope);
        }}
        onsavetask={async (input) => {
          if (task) await source.updateTask(task, input);
        }}
        onclose={close}
      />
    </section>
  {:else}
    <section class="card" data-shape aria-label={t("Details")}>
      <div class="content" bind:this={content}>
      {#if event}
        {@const editable = calendar?.canWrite === true}
        <ItemDetails
          kind="event"
          {event}
          calendarName={calendar?.name ?? ""}
          color={calendar?.color ?? FALLBACK_COLOR}
          onopenlink={openLink}
          onshowday={showDay}
          onclose={close}
          onedit={editable ? startEditing : undefined}
          ondelete={editable ? deleteEvent : undefined}
          onanswer={editable ? answer : undefined}
          onduplicate={editable ? duplicate : undefined}
        />
      {:else if task}
        {#key task.id}
        <ItemDetails
          kind="task"
          {task}
          projectName={project?.name}
          projectColor={project?.color}
          ontoggle={toggle}
          onshowday={showDay}
          onclose={close}
          onedit={isLocked(task) ? undefined : startEditing}
          ondelete={isLocked(task) ? undefined : deleteTask}
          onduplicate={isLocked(task) ? undefined : duplicate}
          onopenlink={openLink}
          subtasks={allTasks.filter((t) => t.parentId === task?.id)}
          parent={allTasks.find((t) => t.id === task?.parentId)}
          onaddsubtask={isLocked(task) ? undefined : addSubtask}
          onopentask={(t) => (task = t)}
        />
        {/key}
      {:else}
        <button class="close" aria-label={t("Close")} title={t("Close (Esc)")} onclick={close}>
          <svg viewBox="0 0 12 12" aria-hidden="true"><path d="m3 3 6 6M9 3 3 9" /></svg>
        </button>
        <p class="message">{error ?? t("Loading…")}</p>
      {/if}
      {#if error && (event || task)}
        <p class="message error">{error}</p>
      {/if}
      </div>
    </section>
  {/if}
</main>

<style>
  :global(body.windar-app) {
    background: transparent;
    color: var(--text);
  }
  .popup {
    padding: 6px; /* room for the card's shadow inside the window */
  }
  .edit {
    position: relative;
    width: 380px;
    height: 760px;
    max-height: calc(100vh - 12px);
    border-radius: 28px;
  }
  .card {
    position: relative;
    max-height: calc(100vh - 12px);
    overflow-x: hidden;
    overflow-y: auto;
    border-radius: 16px;
    background: var(--card);
    border: 1px solid var(--edge);
    box-shadow: 0 8px 22px light-dark(rgb(0 0 0 / 0.2), rgb(0 0 0 / 0.45));
    font-size: 15px;
  }
  /* Keeps the scrollbar out of the rounded corners. */
  .card::-webkit-scrollbar-track {
    margin: 16px 0;
  }
  .content {
    position: relative;
  }
  .close {
    position: absolute;
    top: 10px;
    right: 10px;
    width: 26px;
    height: 26px;
    display: grid;
    place-items: center;
    border: 0;
    border-radius: 7px;
    background: none;
    color: var(--muted);
  }
  .close:hover {
    background: var(--raised-2);
    color: var(--text);
  }
  .close svg {
    width: 11px;
    height: 11px;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.8;
    stroke-linecap: round;
  }
  .message {
    margin: 0;
    padding: 22px 18px;
    color: var(--muted);
  }
  .message.error {
    padding-top: 0;
    color: var(--red-text);
  }
</style>
