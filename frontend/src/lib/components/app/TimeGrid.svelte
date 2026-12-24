<script module lang="ts">
/** The hours of the night unfolded: it stays so from one week to the next. */
const night = $state({ open: false });
</script>

<script lang="ts">
import type { Colored } from "../../eventColors";
import { addDays, addMinutes, differenceInMinutes, isSameDay } from "date-fns";
import { onMount, tick } from "svelte";
import { fade } from "svelte/transition";
import {
  allDayLanes,
  blockTime,
  type GridItem,
  type Placed,
  TASK_MINUTES,
  hourLabel,
  layoutDay,
  lengthText,
  untimedTasks,
} from "../../calendarView";
import { dayKey, dayLabel, eventsOnDay, eventTimeLabel, taskLabel } from "../../dates";
import { DRAG_PIXELS, type Drop, dropAt, type GridPoint, resizeTo, snap, spanOf, timeOn } from "../../drag";
import { GridKeys } from "../../gridKeys.svelte";
import { format, t } from "../../i18n";
import { itemAt } from "../../carry";
import { Carry } from "../../carry.svelte";
import type { Box } from "../../hoverCard";
import { HoverCards } from "../../hoverCard.svelte";
import { localTimeZone, zoneLabel } from "../../eventDraft";
import { dayLoad, hoursText } from "../../miniMonth";
import { prefs } from "../../prefs.svelte";
import type { CalendarEvent, Task, WeatherDay } from "../../types";
import { degrees, skyOf, skyText } from "../../weather";
import {
  columnAt,
  columnShares,
  freeGaps,
  hourScale,
  hourWindow,
  NIGHT_HEIGHT,
  shortTime,
  spanTime,
} from "../../viewLayout";
import { isZone, zoneHour } from "../../zones";
import CarriedCard from "./CarriedCard.svelte";
import DayPanel from "./DayPanel.svelte";
import WeatherIcon from "./WeatherIcon.svelte";
import HoverCard from "./HoverCard.svelte";

/**
 * Week and Day views: one column per day, an all-day row, and the hours of the day below. Items are dragged
 * to another time or day, events by an edge to another length, and empty time to a new event.
 *
 * In a week one day is wider than the others, today at first. Hours of the night with nothing in them are
 * folded into thin rows, so that the rest fits. The Day view has what is on now and the tasks beside it.
 */
interface Props {
  /** The shown days, as read aloud. */
  label: string;
  days: Date[];
  today: Date;
  now: Date;
  events: CalendarEvent[];
  tasks: Task[];
  eventColor: (event: Colored) => string;
  calendarName: (calendarId: string) => string;
  onevent: (event: CalendarEvent, anchor: HTMLElement) => void;
  ontask: (task: Task, anchor: HTMLElement) => void;
  ontoggle: (taskId: string) => void;
  /** Click on an empty part of a day: a new item at that time. Dragged: until `until`. Null: any time. */
  onslot: (day: Date, minutes: number | null, until?: number) => void;
  canMove: (event: CalendarEvent) => boolean;
  /** An item was dropped at another time, or given another length. */
  onmove: (item: GridItem, drop: Drop) => void;
  /** Right click on an item, or on an empty place. */
  onmenu: (e: MouseEvent, item: GridItem | null, at: GridPoint) => void;
  /** The place under the pointer. */
  onhover: (at: GridPoint | null) => void;
  /** Id of the item that shortcuts act on. */
  selectedId: string | null;
  /** The keyboard is on this item, or on none. */
  onfocusitem: (item: GridItem | null) => void;
  /** The day to give the focus to (yyyy-MM-dd), when the keyboard brought the view here. */
  focusDay: string | null;
  /** The arrows went past the shown days, to this one. */
  onleave: (day: string) => void;
  /** The forecast, for the days that have one. */
  weatherOf: (day: Date) => WeatherDay | undefined;
  /** Click on a day's weather. */
  onweather: (day: Date, anchor: HTMLElement) => void;
  /** The day whose weather is open. */
  weatherDay: Date | null;
  /** A day to point out for a moment. */
  picked: Date | null;
  /** Click on a day's number. */
  onday: (day: Date) => void;
}

let {
  label,
  days,
  today,
  now,
  events,
  tasks,
  eventColor,
  calendarName,
  onfocusitem,
  focusDay,
  onleave,
  onevent,
  ontask,
  ontoggle,
  onslot,
  onday,
  weatherOf,
  onweather,
  weatherDay,
  picked,
  canMove,
  onmove,
  onmenu,
  onhover,
  selectedId,
}: Props = $props();

const hover = new HoverCards();
const carry = new Carry(hover);

const HOURS = Array.from({ length: 24 }, (_, h) => h);
const LANE_HEIGHT = 28;
/** Of a task among the hours. */
const TASK_HEIGHT = 26;

const single = $derived(days.length === 1);
const pickedIndex = $derived(picked && !single ? days.findIndex((d) => isSameDay(d, picked)) : -1);
const lanes = $derived(allDayLanes(events, days));
/** The Day view needs this much for the panel beside the hours. */
const PANEL_ROOM = 780;
let width = $state(0);
const panel = $derived(single && width >= PANEL_ROOM);
/** Tasks without a time; the panel has them when it is there. */
const untimed = $derived(days.map((d) => (panel ? [] : untimedTasks(tasks, d))));
/** The rows that bars take over each day: its tasks come below. */
const usedLanes = $derived(
  days.map((_, i) =>
    Math.max(0, ...lanes.filter((l) => l.start <= i && i < l.start + l.span).map((l) => l.lane + 1)),
  ),
);
const allDayRows = $derived(Math.max(0, ...days.map((_, i) => usedLanes[i] + untimed[i].length)));
const columns = $derived(days.map((day) => ({ day, placed: layoutDay(events, tasks, day) })));
const todayIndex = $derived(days.findIndex((d) => isSameDay(d, today)));
/** The Week view tints today's column; the Day view does not need it. */
const tintIndex = $derived(single ? -1 : todayIndex);

/** The day that is wider: today, then the one clicked. */
// svelte-ignore state_referenced_locally
let wide = $state(days.length === 1 ? -1 : days.findIndex((d) => isSameDay(d, today)));
const shares = $derived(columnShares(days.length, wide));
const tracks = $derived(shares.map((s) => `minmax(0, ${(s.width * days.length).toFixed(4)}fr)`).join(" "));

let room = $state(0);
const needed = $derived(hourWindow(columns));
const shown = $derived(night.open ? { from: 0, to: 24 * 60 } : needed);
const scale = $derived(hourScale(shown, room));
const nowMinutes = $derived(clockMinutes(now));
/** The hours of another time zone, beside the local ones. */
const zone = $derived(isZone(prefs.secondTimeZone) ? prefs.secondTimeZone : "");
const loads = $derived(
  days.map((day) => dayLoad({ events: eventsOnDay(events, day), tasks: [] }, day, eventColor)),
);
/** Free time of the Day view, today only from now on. */
const gaps = $derived.by(() => {
  if (!single || days[0] < today) return [];
  const from = todayIndex === 0 ? Math.max(needed.from, Math.ceil(nowMinutes / 15) * 15) : needed.from;
  return freeGaps(columns[0].placed, { from, to: needed.to });
});

/** On while the columns or the hours change size: only then do things glide to their new place. */
let gliding = $state(false);
let glideTimer: ReturnType<typeof setTimeout>;
function glide(): void {
  gliding = true;
  clearTimeout(glideTimer);
  glideTimer = setTimeout(() => (gliding = false), 500);
}

/** A click on a day makes it the wide one; on the wide one, it opens it. */
function pickDay(day: Date, i: number): void {
  if (single || i === wide) {
    onday(day);
    return;
  }
  glide();
  wide = i;
}

async function flipNight(): Promise<void> {
  glide();
  night.open = !night.open;
  await tick();
  // What was on screen stays there.
  if (night.open) scroller.scrollTop = scale.y(needed.from) - NIGHT_HEIGHT;
}

const isPast = (item: GridItem) =>
  item.kind === "event" ? item.event.end <= now : item.task.completed;
/** A task marks a moment: its plate has the moment in the middle, unless something else is that close. */
function isCentered(p: Placed<GridItem>, placed: readonly Placed<GridItem>[]): boolean {
  const reach = TASK_HEIGHT / 2 / scale.px;
  return (
    p.columns === 1 &&
    !(p.item.kind === "task" && p.item.task.durationMinutes) &&
    p.top - reach >= shown.from &&
    placed.every((q) => q === p || q.top + q.height <= p.top - reach || q.top >= p.top + reach)
  );
}
/** What is on right now, and how much of it is over, in percent. */
function progress(event: CalendarEvent): number | null {
  if (event.start > now || event.end <= now) return null;
  return ((now.getTime() - event.start.getTime()) / (event.end.getTime() - event.start.getTime())) * 100;
}

/** What each day holds, for the keyboard: first what has no time, then by time. */
const navDays = $derived(
  columns.map(({ day, placed }, i) => ({
    key: dayKey(day),
    items: [
      ...lanes
        .filter((l) => l.start <= i && i < l.start + l.span)
        .map((l) => ({ id: `all ${l.item.id}`, top: -1 })),
      ...untimed[i].map((task) => ({ id: `all ${task.id}`, top: -1 })),
      ...placed.map((p) => ({ id: `${dayKey(day)} ${idOf(p.item)}`, top: p.top })),
    ],
  })),
);
let root: HTMLElement;
// svelte-ignore state_referenced_locally
const keys = new GridKeys(
  {
    days: () => navDays,
    columns: () => days.length,
    holds: (key) => navDays.some((d) => d.key === key),
    root: () => root,
    onleave: (key) => onleave(key),
  },
  dayKey(days.find((d) => isSameDay(d, today)) ?? days[0]),
);
$effect(() => {
  if (focusDay && navDays.some((d) => d.key === focusDay)) keys.focus({ day: focusDay, item: null });
});

const describeEvent = (event: CalendarEvent, day: Date) =>
  [event.title, eventTimeLabel(event, day), event.location, calendarName(event.calendarId)]
    .filter(Boolean)
    .join(", ");

let scroller: HTMLElement;
let body: HTMLElement;

type Drag = { x: number; y: number; started: boolean; from: GridPoint; to: GridPoint } & (
  | { kind: "move"; item: GridItem }
  | { kind: "resize"; item: GridItem; edge: "start" | "end" }
  | { kind: "create" }
);
let drag = $state.raw<Drag | null>(null);
/** None at all in the Day view when nothing is in it; while dragging, a place to drop on. */
const allDayHeight = $derived(panel && !allDayRows && !drag?.started ? 0 : Math.max(38, 10 + allDayRows * LANE_HEIGHT));
/** The click that ends a drag is not a click. */
let swallowClick = false;
/** How close to the top or bottom a drag scrolls the hours, and how far at a time. */
const EDGE = 36;
const SCROLL_STEP = 14;

const dragged = $derived(
  drag?.started
    ? drag.kind === "create"
      ? null
      : idOf(drag.item)
    : null,
);
/** Where the dragged thing would land: a block in the hours, or a day of the all-day row. */
const ghost = $derived.by(() => {
  if (!drag?.started) return null;
  if (drag.kind === "create") {
    const { from, to } = spanOf(drag.from.minutes ?? 0, drag.to.minutes ?? 0);
    return {
      column: columnOf(drag.from.day),
      top: from,
      height: to - from,
      allDay: false,
      color: "var(--blue)",
    };
  }
  if (drag.kind === "resize") {
    const was = spanOfItem(drag.item);
    const { start, end } = resizeTo(was.start, was.end, drag.edge, drag.to);
    return block(start, end as Date, colorOf(drag.item));
  }
  const { item } = drag;
  const drop = dropAt(item, drag.from, drag.to);
  const color = colorOf(item);
  if (drop.allDay || drag.to.minutes === null)
    return { column: columnOf(drop.start), top: 0, height: 0, allDay: true, color };
  const minutes =
    item.kind === "task"
      ? item.task.durationMinutes || TASK_MINUTES
      : item.event.allDay
        ? 60
        : differenceInMinutes(item.event.end, item.event.start);
  return block(drop.start, addMinutes(drop.start, minutes), color);
});

/** Minutes after midnight on the clock, also on the days the clocks change. */
function clockMinutes(d: Date): number {
  return d.getHours() * 60 + d.getMinutes();
}

function idOf(item: GridItem): string {
  return item.kind === "event" ? item.event.id : item.task.id;
}

function colorOf(item: GridItem): string {
  return item.kind === "event" ? eventColor(item.event) : "#e5483c";
}

/** From when to when an item with a time is. */
function spanOfItem(item: GridItem): { start: Date; end: Date } {
  if (item.kind === "event") return item.event;
  const start = item.task.dueTime as Date;
  return { start, end: addMinutes(start, item.task.durationMinutes || TASK_MINUTES) };
}

function columnOf(day: Date): number {
  return days.findIndex((d) => isSameDay(d, day));
}

function block(start: Date, end: Date, color: string) {
  const top = clockMinutes(start);
  const height = Math.min(differenceInMinutes(end, start), 24 * 60 - top);
  return { column: columnOf(start), top, height, allDay: false, color, start, end };
}

/** The day and time under the pointer. Above the hours is the all-day row. */
function pointAt(e: MouseEvent): GridPoint {
  const box = body.getBoundingClientRect();
  const gutter = body.firstElementChild?.getBoundingClientRect().width ?? 0;
  const day = days[columnAt(shares, (e.clientX - box.left - gutter) / (box.width - gutter))];
  if (e.clientY < scroller.getBoundingClientRect().top) return { day, minutes: null };
  return { day, minutes: scale.minutes(e.clientY - box.top) };
}

type Start =
  | { kind: "move"; item: GridItem }
  | { kind: "resize"; item: GridItem; edge: "start" | "end" }
  | { kind: "create" };

/** `from`: where it is taken from, when that is not in the grid. */
function grab(e: PointerEvent, what: Start, from?: GridPoint): void {
  // Touch scrolls.
  if (e.button !== 0 || e.pointerType === "touch") return;
  if (drag) return; // an edge was taken: its block stays
  if (what.kind === "create" && e.target !== e.currentTarget) return;
  if (what.kind === "move" && what.item.kind === "event" && !canMove(what.item.event)) return;
  const at = from ?? pointAt(e);
  drag = { ...what, x: e.clientX, y: e.clientY, started: false, from: at, to: at };
  if (what.kind === "move") carry.press(e);
}

function onpointermove(e: PointerEvent): void {
  if (!drag) return;
  if (!drag.started && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < DRAG_PIXELS) return;
  const box = scroller.getBoundingClientRect();
  if (e.clientY > box.bottom - EDGE) scroller.scrollTop += SCROLL_STEP;
  else if (e.clientY >= box.top && e.clientY < box.top + EDGE) scroller.scrollTop -= SCROLL_STEP;
  let to = pointAt(e);
  // Only a move can go to the all-day row.
  if (drag.kind !== "move" && to.minutes === null) to = { ...to, minutes: scale.minutes(scroller.scrollTop) };
  drag = { ...drag, started: true, to };
  if (drag.kind === "move") carry.move(e, itemAt(drag.item, dropAt(drag.item, drag.from, to)));
  else hover.close();
}

/** Where the dragged thing lands, on screen. */
function landingBox(): Box | null {
  const block = body.querySelector(".ghost")?.getBoundingClientRect();
  if (block) return block;
  const day = root.querySelector(".col.drop")?.getBoundingClientRect();
  return day ? { left: day.left + 4, top: day.top + 6, width: day.width - 8, height: LANE_HEIGHT - 4 } : null;
}

function onpointerup(): void {
  carry.drop(landingBox());
  const done = drag;
  drag = null;
  if (done?.started) swallowClick = true;
  if (swallowClick) setTimeout(() => (swallowClick = false));
  if (!done?.started) return;
  if (done.kind === "create") {
    const { from, to } = spanOf(done.from.minutes ?? 0, done.to.minutes ?? 0);
    onslot(done.from.day, from, to);
  } else if (done.kind === "resize") {
    const was = spanOfItem(done.item);
    onmove(done.item, resizeTo(was.start, was.end, done.edge, done.to));
  } else onmove(done.item, dropAt(done.item, done.from, done.to));
}

function onclickcapture(e: MouseEvent): void {
  if (!swallowClick) return;
  e.stopPropagation();
  e.preventDefault();
}

function cancelDrag(): void {
  drag = null;
  carry.drop();
}

function onkeydowncapture(e: KeyboardEvent): void {
  if (!drag?.started || e.key !== "Escape") return;
  e.stopPropagation();
  cancelDrag();
  swallowClick = true; // letting go is no click either
}

function openMenu(e: MouseEvent, item: GridItem | null): void {
  e.preventDefault();
  e.stopPropagation();
  const at = pointAt(e);
  onmenu(e, item, at.minutes === null ? at : { ...at, minutes: snap(at.minutes) });
}

/** Space completes a task; Enter opens it, like a click. */
function toggleKey(e: KeyboardEvent, task: Task): void {
  if (e.key !== " ") return;
  e.preventDefault();
  if (!e.repeat) ontoggle(task.id);
}

function slotClick(day: Date, e: MouseEvent): void {
  if (e.target !== e.currentTarget) return; // a block was clicked
  onslot(day, Math.floor(scale.minutes(e.offsetY) / 30) * 30);
}

onMount(() => {
  // When not all fits: start at 8 AM, or a little before the earliest event of the shown days.
  room = scroller.clientHeight;
  tick().then(() => {
    scroller.scrollTop = Math.max(0, scale.y(needed.from) - NIGHT_HEIGHT);
  });
  return () => clearTimeout(glideTimer);
});
</script>

<svelte:window {onpointermove} {onpointerup} onpointercancel={cancelDrag} {onkeydowncapture} />

<div class="frame" class:panel bind:clientWidth={width}>
<div
  class="grid"
  class:gliding
  class:is-dragging={drag?.started}
  class:zoned={zone}
  style:--tracks={tracks}
  role="grid"
  tabindex="-1"
  aria-label={label}
  bind:this={root}
  onfocusin={keys.onfocusin}
  onkeydown={keys.onkeydown}
  {onclickcapture}
  onpointerleave={() => onhover(null)}
  onpointermove={(e) => {
    const at = pointAt(e);
    onhover(at.minutes === null ? at : { ...at, minutes: snap(at.minutes) });
  }}
>
  <div class="head" role="row">
    <div class="gutter zones">
      {#if zone}<span title={zone}>{zoneLabel(zone)}</span><span title={localTimeZone()}>{zoneLabel(localTimeZone())}</span>{/if}
    </div>
    {#each days as day, i (day.getTime())}
      {@const load = loads[i]}
      {@const sky = weatherOf(day)}
      <div class="head-cell" role="columnheader">
        <button
          class="day-head"
          class:today={i === todayIndex}
          class:tint={i === tintIndex}
          class:past={day < today}
          aria-label={dayLabel(day, today)}
          title={single ? undefined : i === wide ? t("Open day") : t("Widen this day")}
          onclick={() => pickDay(day, i)}
        >
          <span class="wd">{format(day, single ? "EEEE" : "EEE").toUpperCase()}</span>
          <span class="line">
            <span class="num">{format(day, "d")}</span>
            <span class="hours-text">{load.hours ? hoursText(load.hours) : load.free && !untimed[i].length ? t("Free") : ""}</span>
          </span>
          <span class="load">
            {#each load.parts as part (part.color)}
              <span style:background={part.color} style:width="{(part.hours / Math.max(10, load.hours)) * 100}%"></span>
            {/each}
          </span>
        </button>
        {#if sky}
          {@const open = weatherDay !== null && isSameDay(weatherDay, day)}
          {@const said = t`Weather: ${skyText(sky.code)}, ${degrees(sky.low)} to ${degrees(sky.high)}`}
          <button
            class="weather"
            class:on={open}
            aria-haspopup="dialog"
            aria-expanded={open}
            aria-label={said}
            title={said}
            onclick={(e) => onweather(day, e.currentTarget)}
          ><WeatherIcon sky={skyOf(sky.code)} size={19} /><span>{degrees(sky.high)}</span></button>
        {/if}
      </div>
    {/each}
  </div>
  {#if pickedIndex >= 0}
    <div
      class="picked"
      style:--left={shares[pickedIndex].left}
      style:--width={shares[pickedIndex].width}
      out:fade={{ duration: 500 }}
    ></div>
  {/if}

  <div class="allday" class:none={!allDayHeight} role="row" style:height="{allDayHeight}px">
    <div class="gutter label">{t("all-day")}</div>
    {#each days as day, i (day.getTime())}
      <div
        class="col"
        class:today={i === tintIndex}
        class:drop={ghost?.allDay && ghost.column === i}
        role="gridcell"
        tabindex="-1"
        oncontextmenu={(e) => openMenu(e, null)}
      >
        {#each untimed[i] as task, n (task.id)}
          <div
            class="bar task glass plain"
            class:high={task.priority === 4}
            class:done={task.completed}
            class:selected={selectedId === task.id}
            class:dragged={dragged === task.id}
            role="presentation"
            {...hover.on({ kind: "task", task })}
            onpointerdown={(e) => grab(e, { kind: "move", item: { kind: "task", task } })}
            oncontextmenu={(e) => openMenu(e, { kind: "task", task })}
            style:top="{6 + (usedLanes[i] + n) * LANE_HEIGHT}px"
            style:left="4px"
            style:width="calc(100% - 8px)"
          >
            <button
              class="tickbox"
              role="checkbox"
              aria-checked={task.completed}
              aria-label={t`Complete ${task.content}`}
              tabindex="-1"
              onclick={() => ontoggle(task.id)}
            ></button>
            <button
              class="bar-text"
              data-nav="all {task.id}"
              tabindex={keys.tabAcross(`all ${task.id}`)}
              aria-label={taskLabel(task)}
              onfocus={() => onfocusitem({ kind: "task", task })}
              onkeydown={(e) => toggleKey(e, task)}
              onclick={(e) => ontask(task, e.currentTarget)}
            >{task.content}</button>
          </div>
        {/each}
      </div>
    {/each}
    <div class="bars" role="gridcell">
      {#each lanes as lane (lane.item.id)}
        {@const last = shares[lane.start + lane.span - 1]}
        <button
          class="bar glass"
          data-nav="all {lane.item.id}"
          tabindex={keys.tabAcross(`all ${lane.item.id}`)}
          aria-label={describeEvent(lane.item, days[lane.start])}
          onfocus={() => onfocusitem({ kind: "event", event: lane.item })}
          class:past={isPast({ kind: "event", event: lane.item })}
          class:before={lane.item.start < days[0]}
          class:after={lane.item.end > addDays(days[days.length - 1], 1)}
          class:selected={selectedId === lane.item.id}
          class:dragged={dragged === lane.item.id}
          {...hover.on({ kind: "event", event: lane.item })}
          onpointerdown={(e) => grab(e, { kind: "move", item: { kind: "event", event: lane.item } })}
          oncontextmenu={(e) => openMenu(e, { kind: "event", event: lane.item })}
          style:--c={eventColor(lane.item)}
          style:top="{6 + lane.lane * LANE_HEIGHT}px"
          style:left="calc({shares[lane.start].left * 100}% + 4px)"
          style:width="calc({(last.left + last.width - shares[lane.start].left) * 100}% - 8px)"
          onclick={(e) => onevent(lane.item, e.currentTarget)}
        >
          {lane.item.title}
        </button>
      {/each}
    </div>
  </div>

  <div class="scroller" bind:this={scroller} bind:clientHeight={room}>
    <div
      class="body"
      role="row"
      bind:this={body}
      style:height="{scale.height}px"
      style:background-size="100% {60 * scale.px}px"
      style:background-position="0 {scale.y(shown.from) - 1}px"
    >
      <div class="gutter hours">
        {#each HOURS as hour (hour)}
          {@const hidden = hour * 60 <= shown.from || hour * 60 >= shown.to}
          <!-- The time of now takes the place of the hour next to it. -->
          {@const covered = todayIndex >= 0 && Math.abs(hour * 60 - nowMinutes) * scale.px < 17}
          <span class="hour" class:hidden={hidden || covered} style:top="{scale.y(hour * 60)}px">{hourLabel(hour)}</span>
          {#if zone}
            <span class="hour other" class:hidden style:top="{scale.y(hour * 60)}px">{zoneHour(timeOn(days[0], hour * 60), zone)}</span>
          {/if}
        {/each}
        {#if todayIndex >= 0}
          <span class="now-time" style:top="{scale.y(nowMinutes)}px" aria-hidden="true">{shortTime(now)}</span>
        {/if}
      </div>
      {#each columns as { day, placed }, i (day.getTime())}
        <div
          class="col slots"
          class:today={i === tintIndex}
          role="gridcell"
          data-nav-day={dayKey(day)}
          tabindex={keys.tab(dayKey(day))}
          aria-label={dayLabel(day, today, navDays[i].items.length)}
          onfocus={(e) => e.target === e.currentTarget && onfocusitem(null)}
          onkeydown={(e) => {
            if (e.key !== "Enter" || e.target !== e.currentTarget) return;
            e.preventDefault();
            onslot(day, null);
          }}
          onclick={(e) => slotClick(day, e)}
          onpointerdown={(e) => grab(e, { kind: "create" })}
          oncontextmenu={(e) => openMenu(e, null)}
        >
          {#each gaps as gap (gap.from)}
            <div class="gap" style:top="{scale.y(gap.from) + 3}px" style:height="{(gap.to - gap.from) * scale.px - 6}px">
              {t`${lengthText((gap.to - gap.from) * 60_000)} of free time`}
            </div>
          {/each}
          {#if i === todayIndex}
            <div class="now" style:top="{scale.y(nowMinutes)}px" aria-hidden="true"></div>
          {/if}
          {#each placed as p (p.item.kind === "event" ? `glow${p.item.event.id}` : `glow${p.item.task.id}`)}
            {#if p.item.kind === "event" && p.item.event.end > now && p.item.event.responseStatus === "accepted"}
              <!-- To the right and low: the title stays on the quiet part of the glass. -->
              <div
                class="glow"
                class:on={p.item.event.start <= now}
                style:--c={eventColor(p.item.event)}
                style:top="calc({scale.y(p.top)}px + {(scale.y(p.top + p.height) - scale.y(p.top)) * 0.1}px)"
                style:height="{(scale.y(p.top + p.height) - scale.y(p.top)) * 1.1}px"
                style:left="{((p.column + 0.3) / p.columns) * 100}%"
                style:width="{(0.75 / p.columns) * 100}%"
              ></div>
            {/if}
          {/each}
          {#each placed as p (p.item.kind === "event" ? `e${p.item.event.id}` : `t${p.item.task.id}`)}
            {@const top = scale.y(p.top)}
            {@const height = scale.y(p.top + p.height) - top - 3}
            {@const roomy = (single || i === wide) && p.columns < 3}
            {@const spacious = single || (i === wide && p.columns === 1)}
            {@const style = `top:${top + 1.5}px;height:${height}px;left:calc(${p.column} * (100% - 10px) / ${p.columns} + 5px);width:calc((100% - 10px) / ${p.columns} - ${p.column < p.columns - 1 ? 3 : 0}px)`}
            {#if p.item.kind === "event"}
              {@const event = p.item.event}
              {@const done = progress(event)}
              {@const left = done === null ? "" : t`${lengthText(event.end.getTime() - now.getTime())} left`}
              <button
                class="block glass"
                data-nav="{dayKey(day)} {event.id}"
                tabindex={keys.tab(dayKey(day), `${dayKey(day)} ${event.id}`)}
                aria-label={describeEvent(event, day)}
                onfocus={() => onfocusitem({ kind: "event", event })}
                class:tentative={event.responseStatus !== "accepted"}
                class:short={height < 44}
                class:mid={height >= 44 && height < 70}
                class:low={height < 76}
                class:wide={roomy}
                class:past={event.end <= now}
                class:on={done !== null}
                class:selected={selectedId === event.id}
                class:dragged={dragged === event.id}
                {style}
                style:--c={eventColor(event)}
                style:--done={done === null ? undefined : `${done}%`}
                onclick={(e) => onevent(event, e.currentTarget)}
                {...hover.on({ kind: "event", event })}
                onpointerdown={(e) => grab(e, { kind: "move", item: { kind: "event", event } })}
                oncontextmenu={(e) => openMenu(e, { kind: "event", event })}
              >
                {#if canMove(event)}
                  {#if isSameDay(event.start, day)}
                    <span
                      class="edge top"
                      role="presentation"
                      onpointerdown={(e) => grab(e, { kind: "resize", item: { kind: "event", event }, edge: "start" })}
                    ></span>
                  {/if}
                  {#if p.top + p.height < 24 * 60 || isSameDay(event.end, day)}
                    <span
                      class="edge bottom"
                      role="presentation"
                      onpointerdown={(e) => grab(e, { kind: "resize", item: { kind: "event", event }, edge: "end" })}
                    ></span>
                  {/if}
                {/if}
                <span class="words">
                  <span class="title">{event.title}</span>
                  {#if event.location}<span class="place">{event.location}</span>{/if}
                </span>
                <span class="time capsule">{done === null ? spanTime(event.start, event.end, !spacious) : spacious ? left : lengthText(event.end.getTime() - now.getTime())}</span>
              </button>
            {:else}
              {@const task = p.item.task}
              {@const centered = isCentered(p, placed)}
              {@const late = !task.completed && task.dueTime !== undefined && task.dueTime < now}
              <div
                class="block task-block glass plain"
                class:done={task.completed}
                class:high={task.priority === 4}
                class:tall={task.durationMinutes && height > 40}
                class:selected={selectedId === task.id}
                class:dragged={dragged === task.id}
                {style}
                style:top="{centered ? top - TASK_HEIGHT / 2 : top + 1}px"
                style:height="{centered ? TASK_HEIGHT : Math.max(22, height)}px"
                role="presentation"
                {...hover.on({ kind: "task", task })}
                onpointerdown={(e) => grab(e, { kind: "move", item: { kind: "task", task } })}
                oncontextmenu={(e) => openMenu(e, { kind: "task", task })}
              >
                <button
                  class="tickbox"
                  role="checkbox"
                  aria-checked={task.completed}
                  aria-label={t`Complete ${task.content}`}
                  tabindex="-1"
                  onclick={() => ontoggle(task.id)}
                ></button>
                <button
                  class="title link"
                  data-nav="{dayKey(day)} {task.id}"
                  tabindex={keys.tab(dayKey(day), `${dayKey(day)} ${task.id}`)}
                  aria-label={taskLabel(task)}
                  onfocus={() => onfocusitem({ kind: "task", task })}
                  onkeydown={(e) => toggleKey(e, task)}
                  onclick={(e) => ontask(task, e.currentTarget)}
                >{task.content}</button>
                <span class="time" class:late>{!task.dueTime || !(single || p.columns === 1) ? "" : late && spacious ? t`Late · ${shortTime(task.dueTime)}` : shortTime(task.dueTime)}</span>
                {#if task.dueTime && !task.completed}
                  <span
                    class="edge bottom"
                    role="presentation"
                    onpointerdown={(e) => grab(e, { kind: "resize", item: { kind: "task", task }, edge: "end" })}
                  ></span>
                {/if}
              </div>
            {/if}
          {/each}
          {#if ghost && !ghost.allDay && ghost.column === i}
            <div class="ghost" style:--c={ghost.color} style:top="{scale.y(ghost.top)}px" style:height="{scale.y(ghost.top + ghost.height) - scale.y(ghost.top)}px">
              {blockTime(timeOn(day, ghost.top), timeOn(day, ghost.top + ghost.height))}
            </div>
          {/if}
        </div>
      {/each}
    </div>
    {#if shown.from > 0}
      <button class="night" style:top="0" onclick={flipNight} title={t("Show the whole day")}>
        <span>{t`Nothing before ${hourLabel(shown.from / 60)}`}</span>
      </button>
    {/if}
    {#if shown.to < 24 * 60}
      <button class="night" style:top="{scale.y(shown.to)}px" onclick={flipNight} title={t("Show the whole day")}>
        <span>{t`Nothing after ${hourLabel(shown.to / 60)}`}</span>
      </button>
    {/if}
  </div>
  {#if night.open && (needed.from > 0 || needed.to < 24 * 60)}
    <button class="fold" onclick={flipNight}>{t("Fold the night")}</button>
  {/if}
</div>
{#if panel}
  <DayPanel
    day={days[0]}
    {today}
    {now}
    {events}
    {tasks}
    {gaps}
    until={needed.to}
    {selectedId}
    {eventColor}
    {onevent}
    {ontask}
    {ontoggle}
    ongrab={(e, task) => grab(e, { kind: "move", item: { kind: "task", task } }, { day: days[0], minutes: null })}
    onmenu={(e, item) => {
      e.preventDefault();
      onmenu(e, item, { day: days[0], minutes: null });
    }}
  />
{/if}
</div>
<CarriedCard {carry} {now} {eventColor} {calendarName} />
<HoverCard cards={hover} {events} {tasks} {now} {eventColor} {calendarName} />

<style>
  .frame {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    height: 100%;
    min-height: 0;
  }
  .frame.panel {
    grid-template-columns: minmax(0, 1fr) clamp(290px, 30%, 372px);
  }
  .grid {
    --gutter: 78px;
    --local: 78px;
    position: relative;
    display: flex;
    flex-direction: column;
    min-height: 0;
    height: 100%;
  }
  .zoned {
    --gutter: 142px;
  }
  .zones {
    display: flex;
    align-items: flex-end;
    padding-bottom: 10px;
    box-sizing: border-box;
    font-size: 11px;
    color: var(--muted);
  }
  .zones span {
    flex: 1 1 0;
    padding-right: 8px;
    text-align: right;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .head,
  .allday,
  .body {
    display: grid;
    grid-template-columns: var(--gutter) var(--tracks);
  }
  /* The hours lose the scrollbar's width: the rows above leave the same room, so the days line up. */
  .head,
  .allday {
    padding-right: var(--scrollbar);
  }
  .gliding :is(.head, .allday, .body, .bar, .block, .now, .now-time, .hour, .gap, .load span) {
    transition:
      grid-template-columns 460ms var(--glide),
      left 460ms var(--glide),
      width 460ms var(--glide),
      top 460ms var(--glide),
      height 460ms var(--glide);
    --glide: cubic-bezier(0.2, 0.8, 0.2, 1);
  }
  .head {
    height: 90px;
    flex-shrink: 0;
  }
  /* Stretches the button over the whole cell. */
  .head-cell {
    position: relative;
    container: day / inline-size;
    display: grid;
    min-width: 0;
  }
  .weather {
    position: absolute;
    top: 8px;
    right: 6px;
    display: flex;
    align-items: center;
    gap: 5px;
    height: 28px;
    padding: 0 8px 0 6px;
    border: 0;
    border-radius: 999px;
    background: none;
    color: var(--text-soft);
    font-size: 13.5px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }
  .weather:hover,
  .weather.on {
    background: var(--raised-2);
  }
  /* No room beside the day's name. */
  @container day (max-width: 104px) {
    .weather {
      padding: 0 5px;
    }
    .weather span {
      display: none;
    }
  }
  .picked {
    --days: calc(100% - var(--gutter) - var(--scrollbar));
    position: absolute;
    z-index: 5;
    top: 0;
    bottom: 0;
    left: calc(var(--gutter) + var(--days) * var(--left));
    width: calc(var(--days) * var(--width));
    background: color-mix(in srgb, var(--blue) 9%, transparent);
    box-shadow: inset 0 0 0 2px var(--blue);
    pointer-events: none;
  }
  .day-head {
    display: flex;
    flex-direction: column;
    align-items: stretch;
    justify-content: center;
    min-width: 0;
    padding: 0 12px;
    border: 0;
    border-left: 1px solid var(--line);
    background: none;
    text-align: left;
    overflow: hidden;
    transition: background 160ms ease;
  }
  .day-head.tint {
    background: var(--today-col);
  }
  .day-head:hover {
    background: var(--raised);
  }
  .wd {
    font-size: 13px;
    color: var(--muted);
    letter-spacing: 0.02em;
  }
  .line {
    display: flex;
    align-items: center;
    gap: 10px;
    height: 36px;
  }
  .num {
    font-family: var(--font-display);
    font-size: 25px;
    font-weight: 600;
    line-height: 1;
  }
  .past .num {
    color: var(--text-dim);
  }
  .today .wd {
    color: var(--blue-text);
  }
  .today .num {
    flex-shrink: 0;
    width: 36px;
    height: 36px;
    margin-left: -6px;
    display: grid;
    place-items: center;
    border-radius: 50%;
    background: var(--blue);
    color: var(--on-accent);
    font-size: 21px;
  }
  .hours-text {
    font-size: 13px;
    color: var(--muted);
    white-space: nowrap;
  }
  .load {
    display: flex;
    gap: 2px;
    height: 4px;
    margin-top: 5px;
  }
  .load span {
    border-radius: 2px;
  }

  .allday {
    position: relative;
    flex-shrink: 0;
    box-sizing: border-box;
    border-bottom: 1px solid var(--edge);
  }
  .allday.none {
    height: 1px !important;
    overflow: hidden;
  }
  .label {
    display: flex;
    align-items: flex-start;
    justify-content: flex-end;
    padding: 9px 12px 0 0;
    font-size: 13px;
    color: var(--muted);
  }
  .col {
    position: relative;
    min-width: 0;
    border-left: 1px solid var(--line);
  }
  .col.today {
    background: var(--today-col);
  }
  .bars {
    position: absolute;
    inset: 0 var(--scrollbar) 0 var(--gutter);
    pointer-events: none;
  }
  .bar {
    position: absolute;
    height: 24px;
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 0 10px;
    box-sizing: border-box;
    border: 0;
    border-radius: 7px;
    font-size: 14px;
    font-weight: 600;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    text-align: left;
    pointer-events: auto;
  }
  /* It began before, or goes on after, the days shown. */
  .bar.before {
    border-top-left-radius: 0;
    border-bottom-left-radius: 0;
  }
  .bar.after {
    border-top-right-radius: 0;
    border-bottom-right-radius: 0;
  }
  .bar.task {
    padding-left: 6px;
    border-radius: 999px;
    font-weight: 500;
  }
  .bar-text {
    flex: 1;
    min-width: 0;
    padding: 0;
    border: 0;
    background: none;
    text-align: left;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .scroller {
    position: relative;
    flex: 1;
    min-height: 0;
    overflow-y: scroll; /* always there, so its width is always taken */
  }
  .body {
    position: relative;
    background-image: linear-gradient(var(--line) 1px, transparent 1px);
  }
  .hours {
    position: relative;
    background: var(--main);
  }
  .hour {
    position: absolute;
    right: 12px;
    transform: translateY(-50%);
    font-size: 13px;
    color: var(--muted);
    white-space: nowrap;
  }
  .hour.other {
    right: var(--local);
    color: var(--faint);
  }
  .hour.hidden {
    visibility: hidden;
  }
  .now-time {
    position: absolute;
    right: 7px;
    z-index: 2;
    transform: translateY(-50%);
    padding: 2px 7px;
    border-radius: 999px;
    background: var(--now);
    color: #ffffff;
    font-size: 12px;
    font-weight: 600;
    white-space: nowrap;
  }
  .slots {
    min-height: 100%;
  }
  .night {
    position: absolute;
    left: 0;
    right: 0;
    z-index: 1;
    display: grid;
    place-items: center;
    height: 26px;
    padding: 0;
    border: 0;
    background: repeating-linear-gradient(135deg, transparent 0 6px, var(--raised) 6px 7px);
    font-size: 12px;
    color: var(--muted);
  }
  .night span,
  .fold {
    padding: 2px 10px;
    border-radius: 999px;
    background: var(--main);
  }
  .night:hover {
    color: var(--text);
  }
  .fold {
    position: absolute;
    right: calc(var(--scrollbar) + 12px);
    bottom: 12px;
    z-index: 4;
    height: 32px;
    padding: 0 15px;
    border: 1px solid var(--edge-2);
    background: var(--menu);
    font-size: 13px;
  }
  .fold:hover {
    background: var(--raised);
  }
  .block {
    container-type: inline-size;
    position: absolute;
    z-index: 2;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 2px;
    padding: 6px 8px 7px 11px;
    box-sizing: border-box;
    border: 0;
    border-radius: 13px;
    backdrop-filter: blur(9px) saturate(1.5);
    text-align: left;
    overflow: hidden;
  }
  .words {
    min-width: 0;
    overflow: hidden;
  }
  .title {
    display: block;
    max-width: 100%;
    font-size: 14px;
    font-weight: 600;
    line-height: 18px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .block:not(.low, .task-block) .title {
    white-space: normal;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    -webkit-box-orient: vertical;
  }
  .time,
  .place {
    display: block;
    font-size: 13px;
    line-height: 17px;
    color: var(--text-soft);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .past .place {
    color: inherit;
  }
  .low .place {
    display: none;
  }
  .time.capsule {
    align-self: flex-start;
    margin-left: -4px;
    font-size: 12.5px;
    line-height: 20px;
    color: var(--ink);
  }
  .past > .time.capsule,
  .tentative > .time.capsule {
    color: inherit;
  }
  .on > .capsule {
    align-self: stretch;
  }
  /* One line: the time only where both fit. */
  .short {
    flex-direction: row;
    align-items: center;
    padding: 0 5px 0 11px;
    gap: 8px;
  }
  .short > .words {
    flex: 1;
  }
  .short > .time.capsule {
    align-self: center;
    margin: 0;
    line-height: 17px;
  }
  .mid.wide {
    flex-direction: row;
    align-items: center;
    gap: 10px;
  }
  .mid.wide > .words {
    flex: 1;
  }
  .mid.wide .place {
    display: block;
  }
  .mid.wide > .capsule {
    align-self: center;
  }
  .mid.wide.on > .capsule {
    min-width: 150px;
  }
  @container (max-width: 150px) {
    .short > .time {
      display: none;
    }
  }
  @container (max-width: 58px) {
    .capsule {
      display: none;
    }
  }
  .glow.on {
    opacity: 0.75;
  }
  .title.link {
    padding: 0;
    border: 0;
    background: none;
    text-align: left;
  }
  .task-block {
    flex-direction: row;
    align-items: center;
    gap: 8px;
    padding: 0 11px 0 5px;
    border-radius: 999px;
  }
  /* It takes some time: a block like an event's. */
  .task-block.tall {
    align-items: flex-start;
    padding-top: 5px;
    border-radius: 12px;
  }
  .task-block .title {
    flex: 1;
    font-weight: 500;
  }
  .late {
    color: light-dark(#9c1c13, #ffa79e);
    font-weight: 600;
  }
  .done .title,
  .done .bar-text {
    color: var(--muted);
  }
  .gap {
    position: absolute;
    left: 5px;
    right: 5px;
    box-sizing: border-box;
    display: grid;
    place-items: center;
    border: 1px dashed var(--edge-2);
    border-radius: 9px;
    font-size: 13px;
    color: var(--muted);
    pointer-events: none; /* a click makes an event there */
  }
  /* Behind the events: it never crosses their words. */
  .now {
    position: absolute;
    left: 0;
    right: 0;
    z-index: 1;
    height: 2px;
    margin-top: -1px;
    background: var(--now);
    pointer-events: none;
  }
  .now::before {
    content: "";
    position: absolute;
    left: -6px;
    top: -4px;
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: var(--now);
  }
  .is-dragging,
  .is-dragging * {
    cursor: grabbing !important;
    user-select: none;
  }
  .dragged {
    opacity: 0.4;
  }
  .selected {
    outline: 2px solid light-dark(
      color-mix(in srgb, var(--c) 70%, black),
      color-mix(in srgb, var(--c) 70%, white)
    );
    outline-offset: -2px;
  }
  .col.drop {
    background: color-mix(in srgb, var(--blue) 25%, transparent);
  }
  .edge {
    position: absolute;
    left: 0;
    right: 0;
    height: 7px;
    cursor: ns-resize;
  }
  .edge.top {
    top: 0;
  }
  .edge.bottom {
    bottom: 0;
  }
  .ghost {
    position: absolute;
    left: 5px;
    right: 5px;
    z-index: 3;
    box-sizing: border-box;
    padding: 3px 9px;
    border: 2px solid var(--c);
    border-radius: 9px;
    background: color-mix(in srgb, var(--c) 45%, transparent);
    font-size: 13px;
    font-weight: 600;
    white-space: nowrap;
    overflow: hidden;
    pointer-events: none;
  }
  @media (prefers-reduced-motion: reduce) {
    .gliding :is(.head, .allday, .body, .bar, .block, .now, .now-time, .hour, .gap, .load span) {
      transition: none;
    }
  }
</style>
