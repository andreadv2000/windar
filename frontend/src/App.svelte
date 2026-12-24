<script lang="ts">
import { addDays, format, parse } from "date-fns";
import { onMount } from "svelte";
import { covers } from "./lib/calendarView";
import AgendaPanel from "./lib/components/app/AgendaPanel.svelte";
import MiniMonth from "./lib/components/app/MiniMonth.svelte";
import DateFocus from "./lib/components/DateFocus.svelte";
import ResizeGrip from "./lib/components/ResizeGrip.svelte";
import StatusBanner from "./lib/components/StatusBanner.svelte";
import { dayFacts } from "./lib/dayFacts";
import type { TaskDrag } from "./lib/drag";
import { MockSource } from "./lib/mockSource";
import { listenToSettings, prefs } from "./lib/prefs.svelte";
import { isNative, PythonSource } from "./lib/pythonSource";
import { watchShape } from "./lib/shape";
import { WidgetState } from "./lib/state.svelte";
import type { AppForm } from "./lib/types";

/** In a widget lower than this the calendar starts as one week, to leave room for the agenda. */
const LOW_WIDGET = 560;

const native = isNative();
const source = native ? new PythonSource() : new MockSource();
const widget = new WidgetState(source);
let panel: AgendaPanel;
let root: HTMLElement;
let drag = $state<TaskDrag>({ over: null, landed: null, dragging: false });
/** The day pointed at in the calendar. */
let hovered = $state<Date | null>(null);

const day = $derived(hovered ?? widget.selected);
const facts = $derived(
  dayFacts(
    widget.itemsFor(day),
    day,
    widget.today,
    covers(widget.loaded, { start: day, end: addDays(day, 1) }),
  ),
);

let zoom = 1;
let folded = $state(false);
/** What the height asked for last; once the user folds or unfolds, theirs stays. */
let foldedByHeight = false;
function fitHeight(): void {
  const low = window.innerHeight / zoom < LOW_WIDGET;
  if (folded === foldedByHeight) folded = low;
  foldedByHeight = low;
}

function pickDay(picked: Date): void {
  panel.showAgenda();
  widget.focusOn(picked);
}

/** The main window holds the views and "My calendars"; in the browser it is the ?view=app page. */
function openApp(): void {
  if (native) widget.openMainWindow();
  else window.open("?view=app", "_blank");
}

function openForm(form: AppForm): void {
  if (native) widget.openForm(form);
  else openApp();
}

/** A click on an event or task: its details in a floating window beside the widget (in the browser,
 * during development, the details page opens in a new tab). */
function openDetails(kind: "event" | "task", id: string, on: Date, anchor: HTMLElement): void {
  if (native) widget.openDetails(kind, id, on, Math.max(0, anchor.getBoundingClientRect().top));
  else
    window.open(
      `?view=details&kind=${kind}&id=${encodeURIComponent(id)}&day=${format(on, "yyyy-MM-dd")}`,
      "_blank",
    );
}

/** Tray icon › Size: everything scales; the layout keeps its size in unzoomed pixels. */
function setZoom(next: number): void {
  zoom = next;
  const html = document.documentElement;
  html.style.setProperty("zoom", String(next));
  html.style.setProperty("--zoom", String(next));
  fitHeight();
}

/** Called by the app after the main window created an item or changed an account. */
async function onChanged(changed: string | null): Promise<void> {
  await widget.load(true);
  if (changed) pickDay(parse(changed, "yyyy-MM-dd", new Date()));
}

// Load whatever the screen needs whenever it changes.
let placed = false;
$effect(() => {
  void widget.needed;
  widget.ensureLoaded().then(() => {
    // Once the first data is in, put today at the top of the agenda.
    if (!placed) widget.focusOn(widget.selected);
    placed = true;
  });
});

$effect(() => {
  const refresh = setInterval(() => widget.load(), prefs.refreshMinutes * 60 * 1000);
  return () => clearInterval(refresh);
});

onMount(() => {
  listenToSettings(source);
  fitHeight();
  const clock = setInterval(() => widget.tick(), 60 * 1000);
  const stopShape = native ? watchShape(root, (rects) => widget.setShape(rects)) : () => {};
  window.__wincalRefresh = () => widget.load(true); // called by the tray icon's "Refresh"
  window.__wincalChanged = onChanged;
  window.__wincalZoom = setZoom;
  return () => {
    clearInterval(clock);
    stopShape();
  };
});
</script>

<svelte:window onresize={fitHeight} />

<main class="widget" class:native class:carrying={drag.dragging} bind:this={root}>
  <section class="panel top" data-shape>
    <div class="columns">
      <DateFocus
        {day}
        {facts}
        passing={hovered !== null}
        {folded}
        onnew={() => openForm({ action: "new-event", day: widget.selected })}
        onopenapp={openApp}
      />
      <MiniMonth
        today={widget.today}
        now={widget.now}
        cursor={widget.selected}
        mode="day"
        month={widget.month}
        focus={widget.selected}
        itemsFor={widget.itemsFor}
        events={widget.events}
        loaded={widget.loaded}
        eventColor={widget.eventColor}
        over={drag.over}
        landed={drag.landed}
        dragging={drag.dragging}
        onstep={(delta, unit) => (unit === "week" ? widget.stepWeek(delta) : widget.stepMonth(delta))}
        ontoday={() => widget.focusOn(widget.today)}
        onpick={pickDay}
        onmonth={(month) => widget.showMonth(month)}
        onyear={(year) => (widget.pickerYear = year)}
        onhover={(at) => (hovered = at)}
        bind:folded
      />
    </div>
  </section>
  {#if widget.status}
    <StatusBanner status={widget.status} />
  {/if}
  <section class="panel lists" data-shape>
    <AgendaPanel
      bind:this={panel}
      bind:drag
      today={widget.today}
      now={widget.now}
      days={widget.days}
      scrollRequest={widget.scrollRequest}
      itemsFor={widget.itemsFor}
      eventColor={widget.eventColor}
      calendarName={widget.calendarName}
      projectName={widget.projectName}
      undated={widget.undated}
      tasks={widget.tasks}
      onnewtask={() => openForm({ action: "new-task" })}
      onundated={() => widget.loadProjects()}
      onschedule={(task, due) => widget.scheduleTask(task, due)}
      onpickdate={(task) => openForm({ action: "edit-task", id: task.id })}
      onvisibleday={(visible) => widget.select(visible)}
      onevent={(event, anchor, on) => openDetails("event", event.id, on, anchor)}
      ontask={(task, anchor, on) => openDetails("task", task.id, on, anchor)}
      ontoggle={(id) => widget.toggleTask(id)}
      tabsWidth={1200}
    />
    {#if native}
      <ResizeGrip resize={(width, height) => widget.resizeWidget(width, height)} />
    {/if}
  </section>
  {#if widget.error}
    <p class="error" data-shape role="alert">{widget.error}</p>
  {/if}
</main>

<style>
  .widget {
    display: flex;
    flex-direction: column;
    gap: 10px;
    width: var(--widget-width);
    height: 100vh;
    padding: 6px;
    box-sizing: border-box;
  }
  .widget.native {
    /* The window is the zoomed size: lay out at the unzoomed one. */
    width: calc(100vw / var(--zoom, 1));
    height: calc(100vh / var(--zoom, 1));
  }
  .panel {
    border: 1px solid var(--edge);
    border-radius: 16px;
    background: var(--sidebar);
    box-shadow: 0 2px 6px light-dark(rgb(0 0 0 / 0.18), rgb(0 0 0 / 0.35)); /* fits the 6 px window padding */
    overflow: hidden;
  }
  .top {
    flex-shrink: 0;
    container-type: inline-size;
  }
  .columns {
    display: grid;
    grid-template-columns: 138px minmax(0, 1fr);
    padding-top: 14px;
  }
  @container (max-width: 469px) {
    .columns {
      grid-template-columns: minmax(0, 1fr);
    }
  }
  .lists {
    position: relative; /* the resize grip sits in its corner */
    display: flex;
    flex: 1;
    min-height: 0;
    padding-top: 12px;
    --corner: 20px; /* keeps the scrollbar out of the rounded corner */
  }
  .carrying,
  .carrying :global(*) {
    cursor: grabbing !important;
  }
  .error {
    margin: 0;
    padding: 8px 14px;
    border-radius: 12px;
    background: var(--error-bg);
    color: var(--error-text);
    font-size: 13px;
  }
</style>
