<script lang="ts">
import { addDays, differenceInCalendarDays, isSameDay, isSameMonth, parse, startOfMonth } from "date-fns";
import { type GridItem, isAllDayLike, weekNumber } from "../../calendarView";
import { itemAt } from "../../carry";
import { Carry } from "../../carry.svelte";
import {
  dayKey,
  dayLabel,
  eventsOnDay,
  eventTimeLabel,
  monthWeeks,
  taskLabel,
  tasksOnDay,
  weekdayLabels,
} from "../../dates";
import { DRAG_PIXELS, type Drop, type GridPoint, timeOn } from "../../drag";
import type { Colored } from "../../eventColors";
import { GridKeys } from "../../gridKeys.svelte";
import type { Box } from "../../hoverCard";
import { HoverCards } from "../../hoverCard.svelte";
import { format, t } from "../../i18n";
import { prefs } from "../../prefs.svelte";
import type { CalendarEvent, Task } from "../../types";
import { monthWeek, shortTime } from "../../viewLayout";
import CarriedCard from "./CarriedCard.svelte";
import HoverCard from "./HoverCard.svelte";

/**
 * Month view: the weeks of a month. What lasts days is one bar across them; each day has as many items as
 * fit, and "+N more". Items are dragged to another day.
 */
interface Props {
  /** The month, as read aloud. */
  label: string;
  month: Date;
  today: Date;
  now: Date;
  events: CalendarEvent[];
  tasks: Task[];
  eventColor: (event: Colored) => string;
  calendarName: (calendarId: string) => string;
  /** As in TimeGrid. */
  onfocusitem: (item: GridItem | null) => void;
  focusDay: string | null;
  onleave: (day: string) => void;
  ontoggle: (taskId: string) => void;
  onevent: (event: CalendarEvent, anchor: HTMLElement) => void;
  ontask: (task: Task, anchor: HTMLElement) => void;
  /** A day is chosen: show all of it next to `anchor`. */
  onpeek: (day: Date, anchor: HTMLElement) => void;
  /** The day shown that way. */
  peeked: Date | null;
  onnew: (day: Date) => void;
  /** Click on the number of a week. */
  onweek: (first: Date) => void;
  canMove: (event: CalendarEvent) => boolean;
  onmove: (item: GridItem, drop: Drop) => void;
  onmenu: (e: MouseEvent, item: GridItem | null, at: GridPoint) => void;
  onhover: (at: GridPoint | null) => void;
  selectedId: string | null;
}

let {
  label,
  month,
  today,
  now,
  events,
  tasks,
  eventColor,
  calendarName,
  onfocusitem,
  focusDay,
  onleave,
  ontoggle,
  onevent,
  ontask,
  onpeek,
  peeked,
  onnew,
  onweek,
  canMove,
  onmove,
  onmenu,
  onhover,
  selectedId,
}: Props = $props();

const hover = new HoverCards(true);
const carry = new Carry(hover);
const weeks = $derived(monthWeeks(month));

/** The number of a day, and a line below it, in pixels. */
const NUMBER_HEIGHT = 34;
const LINE_HEIGHT = 25;
let height = $state(0);
/** Lines in a day: as many as fit. */
const rows = $derived(Math.max(2, Math.floor((height / weeks.length - NUMBER_HEIGHT - 3) / LINE_HEIGHT)));

/** What a day has besides the bars: events by time, then tasks. */
function itemsOf(day: Date): GridItem[] {
  return [
    ...eventsOnDay(events, day)
      .filter((e) => !isAllDayLike(e))
      .map((event) => ({ kind: "event" as const, event })),
    ...tasksOnDay(tasks, day, today).map(({ task }) => ({ kind: "task" as const, task })),
  ];
}

const laid = $derived(weeks.map((week) => monthWeek(week, events, rows, itemsOf)));
/** A bar has a part in each week. */
const barId = (week: number, event: CalendarEvent) => `week${week} ${event.id}`;
const isPast = (item: GridItem) => (item.kind === "event" ? item.event.end <= now : item.task.completed);

const navDays = $derived(
  weeks.flatMap((week, w) =>
    week.map((day, i) => {
      const key = dayKey(day);
      const { bars, days } = laid[w];
      const minutes = (d: Date | undefined) =>
        d && isSameDay(d, day) ? d.getHours() * 60 + d.getMinutes() : -1;
      return {
        key,
        items: [
          ...bars
            .filter((b) => b.start <= i && i < b.start + b.span)
            .map((b) => ({ id: barId(w, b.item), top: -1 })),
          ...days[i].items.map((item) => ({
            id: `${key} ${idOf(item)}`,
            top: minutes(item.kind === "event" ? item.event.start : item.task.dueTime),
          })),
          ...(days[i].more ? [{ id: `${key} more`, top: 24 * 60 }] : []),
        ],
      };
    }),
  ),
);
let root: HTMLElement;
// svelte-ignore state_referenced_locally
const keys = new GridKeys(
  {
    days: () => navDays,
    columns: () => 7,
    holds: (key) => key.startsWith(dayKey(month).slice(0, 7)),
    root: () => root,
    onleave: (key) => onleave(key),
  },
  dayKey(isSameMonth(today, month) ? today : startOfMonth(month)),
);
$effect(() => {
  if (focusDay && navDays.some((d) => d.key === focusDay)) keys.focus({ day: focusDay, item: null });
});

interface Drag {
  item: GridItem;
  from: Date;
  x: number;
  y: number;
  started: boolean;
  /** The day under the pointer. */
  over: Date | null;
}
let drag = $state.raw<Drag | null>(null);
let swallowClick = false;
const dragged = $derived(drag?.started ? idOf(drag.item) : null);

function idOf(item: GridItem): string {
  return item.kind === "event" ? item.event.id : item.task.id;
}

/** The day under the pointer, also below a bar. */
function dayAt(e: MouseEvent): Date | null {
  const cell = document
    .elementsFromPoint(e.clientX, e.clientY)
    .find((el) => el instanceof HTMLElement && el.dataset.day && root.contains(el)) as
    | HTMLElement
    | undefined;
  return cell?.dataset.day ? parse(cell.dataset.day, "yyyy-MM-dd", new Date()) : null;
}

function grab(e: PointerEvent, item: GridItem, from: Date): void {
  if (e.button !== 0 || e.pointerType === "touch") return;
  if (item.kind === "event" && !canMove(item.event)) return;
  drag = { item, from, x: e.clientX, y: e.clientY, started: false, over: null };
  carry.press(e);
}

function onpointermove(e: PointerEvent): void {
  if (!drag) return;
  if (!drag.started && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < DRAG_PIXELS) return;
  drag = { ...drag, started: true, x: e.clientX, y: e.clientY, over: dayAt(e) };
  const { item, from, over } = drag;
  carry.move(e, over && !isSameDay(over, from) ? itemAt(item, dropOn(item, from, over)) : item);
}

/** `item`, taken on the day `from`, on the day `over`: its time stays. */
function dropOn(item: GridItem, from: Date, over: Date): Drop {
  if (item.kind === "event") {
    const { start, allDay } = item.event;
    return { start: addDays(start, differenceInCalendarDays(over, from)), allDay };
  }
  // An overdue task is listed under today: it goes to the very day it is dropped on.
  const time = item.task.dueTime;
  return { start: timeOn(over, time ? time.getHours() * 60 + time.getMinutes() : 0), allDay: !time };
}

/** The first line of the day under the pointer, on screen; none when nothing moves. */
function landingBox(): Box | null {
  if (!drag?.over || isSameDay(drag.over, drag.from)) return null;
  const day = root.querySelector(".cell.drop")?.getBoundingClientRect();
  return day
    ? { left: day.left + 6, top: day.top + NUMBER_HEIGHT, width: day.width - 12, height: LINE_HEIGHT - 3 }
    : null;
}

function cancelDrag(): void {
  drag = null;
  carry.drop();
}

function onpointerup(): void {
  carry.drop(landingBox());
  const done = drag;
  drag = null;
  if (done?.started) swallowClick = true;
  if (swallowClick) setTimeout(() => (swallowClick = false));
  if (!done?.started) return;
  if (!done.over || isSameDay(done.over, done.from)) return;
  onmove(done.item, dropOn(done.item, done.from, done.over));
}

/** What an item says and does, in its day or as a bar. */
function attributes(item: GridItem, day: Date, nav: string) {
  const label =
    item.kind === "task"
      ? taskLabel(item.task)
      : [item.event.title, eventTimeLabel(item.event, day), calendarName(item.event.calendarId)]
          .filter(Boolean)
          .join(", ");
  return {
    "data-nav": nav,
    "aria-label": label,
    onfocus: () => onfocusitem(item),
    onclick: (e: MouseEvent & { currentTarget: HTMLElement }) =>
      item.kind === "event" ? onevent(item.event, e.currentTarget) : ontask(item.task, e.currentTarget),
    onkeydown: (e: KeyboardEvent) => {
      if (item.kind !== "task" || e.key !== " ") return;
      e.preventDefault(); // Space completes it; Enter opens it, like a click
      if (!e.repeat) ontoggle(item.task.id);
    },
  };
}

function peek(e: MouseEvent | KeyboardEvent, day: Date): void {
  const cell = (e.currentTarget as HTMLElement).closest<HTMLElement>("[data-day]");
  if (cell) onpeek(day, cell);
}

function openMenu(e: MouseEvent, item: GridItem | null, day: Date): void {
  e.preventDefault();
  e.stopPropagation();
  onmenu(e, item, { day, minutes: null });
}
</script>

<svelte:window
  {onpointermove}
  {onpointerup}
  onpointercancel={cancelDrag}
  onkeydowncapture={(e) => {
    if (!drag?.started || e.key !== "Escape") return;
    e.stopPropagation();
    cancelDrag();
    swallowClick = true; // letting go is no click either
  }}
/>

<div
  class="month"
  class:is-dragging={drag?.started}
  class:numbered={prefs.weekNumbers}
  role="grid"
  tabindex="-1"
  aria-label={label}
  bind:this={root}
  onfocusin={keys.onfocusin}
  onkeydown={keys.onkeydown}
  onpointerleave={() => onhover(null)}
  onclickcapture={(e) => {
    if (!swallowClick) return;
    e.stopPropagation();
    e.preventDefault();
  }}
>
  <div class="weekdays" role="row">
    {#each weekdayLabels("EEE") as wd (wd)}<span role="columnheader">{wd.toUpperCase()}</span>{/each}
  </div>
  <div class="weeks" bind:clientHeight={height} style:--lines={weeks.length}>
    {#each weeks as week, w (week[0].getTime())}
      <div class="week" role="row">
        {#if prefs.weekNumbers}
          {@const n = weekNumber(week[0])}
          <button class="week-number" tabindex="-1" title={t`Week ${n}`} aria-label={t`Week ${n}`} onclick={() => onweek(week[0])}>{n}</button>
        {/if}
        {#each week as day, i (day.getTime())}
          {@const { items, more, taken } = laid[w].days[i]}
          {@const key = dayKey(day)}
          <div
            class="cell"
            class:other={!isSameMonth(day, month)}
            class:weekend={day.getDay() % 6 === 0}
            class:peeked={peeked && isSameDay(peeked, day)}
            class:drop={drag?.started && drag.over && isSameDay(drag.over, day)}
            data-day={key}
            data-nav-day={key}
            role="gridcell"
            tabindex={keys.tab(key)}
            aria-label={dayLabel(day, today, itemsOf(day).length + laid[w].bars.filter((l) => l.start <= i && i < l.start + l.span).length)}
            onfocus={(e) => e.target === e.currentTarget && onfocusitem(null)}
            onkeydown={(e) => {
              if (e.key !== "Enter" || e.target !== e.currentTarget) return;
              e.preventDefault();
              peek(e, day);
            }}
            onclick={(e) => !(e.target as HTMLElement).closest("li") && peek(e, day)}
            onpointerenter={() => onhover({ day, minutes: null })}
            oncontextmenu={(e) => openMenu(e, null, day)}
            ondblclick={(e) => !(e.target as HTMLElement).closest("li") && onnew(day)}
          >
            <span class="num" class:is-today={isSameDay(day, today)}>{format(day, "d")}</span>
            <ul style:padding-top="{taken * LINE_HEIGHT}px">
              {#each items as item (idOf(item))}
                <li
                  class:dragged={dragged === idOf(item)}
                  class:selected={selectedId === idOf(item)}
                  onpointerdown={(e) => grab(e, item, day)}
                  oncontextmenu={(e) => openMenu(e, item, day)}
                >
                  <button
                    class="chip glass"
                    class:plain={item.kind === "task"}
                    class:high={item.kind === "task" && item.task.priority === 4}
                    class:done={item.kind === "task" && item.task.completed}
                    class:past={item.kind === "event" && isPast(item)}
                    class:tentative={item.kind === "event" && item.event.responseStatus !== "accepted"}
                    style:--c={item.kind === "event" ? eventColor(item.event) : undefined}
                    tabindex={keys.tab(key, `${key} ${idOf(item)}`)}
                    {...hover.on(item)}
                    {...attributes(item, day, `${key} ${idOf(item)}`)}
                  >
                    {#if item.kind === "event"}
                      <span class="title">{item.event.title}</span>
                      {#if isSameDay(item.event.start, day)}<span class="time capsule">{shortTime(item.event.start)}</span>{/if}
                    {:else}
                      <span class="tickbox"></span>
                      <span class="title">{item.task.content}</span>
                      {#if item.task.dueTime}<span class="time">{shortTime(item.task.dueTime)}</span>{/if}
                    {/if}
                  </button>
                </li>
              {/each}
              {#if more}
                <li><button class="more" data-nav="{key} more" tabindex={keys.tab(key, `${key} more`)} onclick={(e) => peek(e, day)}>{t`+${more} more`}</button></li>
              {/if}
            </ul>
          </div>
        {/each}
        <div class="bars" role="gridcell">
          {#each laid[w].bars as bar (bar.item.id)}
            {@const item = { kind: "event" as const, event: bar.item }}
            {@const first = week[bar.start]}
            <button
              class="bar glass"
              class:tentative={bar.item.responseStatus !== "accepted"}
              class:before={bar.item.start < week[0]}
              class:after={bar.item.end > addDays(week[6], 1)}
              class:past={isPast(item)}
              class:selected={selectedId === bar.item.id}
              class:dragged={dragged === bar.item.id}
              tabindex={keys.tabAcross(barId(w, bar.item))}
              style:--c={eventColor(bar.item)}
              style:top="{NUMBER_HEIGHT + bar.lane * LINE_HEIGHT}px"
              style:left="calc({bar.start} * 100% / 7 + 6px)"
              style:width="calc({bar.span} * 100% / 7 - 12px)"
              onpointerdown={(e) => grab(e, item, dayAt(e) ?? first)}
              oncontextmenu={(e) => openMenu(e, item, dayAt(e) ?? first)}
              {...hover.on(item)}
              {...attributes(item, first, barId(w, bar.item))}
            >
              {bar.item.title}
            </button>
          {/each}
        </div>
      </div>
    {/each}
  </div>
</div>

<CarriedCard {carry} {now} {eventColor} {calendarName} />
<HoverCard cards={hover} {events} {tasks} {now} {eventColor} {calendarName} />

<style>
  .is-dragging,
  .is-dragging * {
    cursor: grabbing !important;
    user-select: none;
  }
  .dragged {
    opacity: 0.4;
  }
  .selected .chip {
    box-shadow: inset 0 0 0 2px var(--blue);
  }
  .bar.selected {
    outline: 2px solid color-mix(in srgb, var(--c) 70%, light-dark(black, white));
    outline-offset: -2px;
  }
  .cell.drop {
    background: color-mix(in srgb, var(--blue) 25%, transparent);
  }
  .month {
    display: flex;
    flex-direction: column;
    height: 100%;
    min-height: 0;
  }
  .numbered .weekdays,
  .numbered .weeks {
    padding-left: var(--numbers);
  }
  .numbered {
    --numbers: 36px;
  }
  .week-number {
    position: absolute;
    top: 0;
    bottom: 0;
    left: calc(-1 * var(--numbers));
    width: var(--numbers);
    padding: 11px 0 0;
    display: flex;
    justify-content: center;
    align-items: flex-start;
    border-right: 1px solid var(--line);
    border-bottom: 1px solid var(--line);
    box-sizing: border-box;
    color: var(--faint);
    font-size: 12px;
    font-variant-numeric: tabular-nums;
  }
  .week-number:hover {
    background: var(--raised);
    color: var(--text);
  }
  .weekdays,
  .week {
    display: grid;
    grid-template-columns: repeat(7, minmax(0, 1fr));
  }
  .weekdays span {
    padding: 9px 14px 8px;
    font-size: 13px;
    color: var(--muted);
    border-bottom: 1px solid var(--line);
  }
  .weeks {
    flex: 1;
    min-height: 0;
    display: grid;
    grid-template-rows: repeat(var(--lines), minmax(0, 1fr));
  }
  .week {
    position: relative;
    min-height: 0;
  }
  .cell {
    min-width: 0;
    min-height: 0;
    padding: 5px 6px 0;
    border-right: 1px solid var(--line);
    border-bottom: 1px solid var(--line);
    overflow: hidden;
    transition: background 160ms ease;
  }
  .cell.weekend {
    background: light-dark(#f2f2f5, #232325);
  }
  .cell:hover,
  .cell.peeked {
    background: var(--raised);
  }
  .num {
    display: grid;
    place-items: center;
    width: 26px;
    height: 26px;
    border-radius: 50%;
    font-size: 14px;
    font-weight: 600;
  }
  .cell.other .num {
    font-weight: 400;
    color: var(--off-text);
  }
  .num.is-today {
    background: var(--blue);
    color: var(--on-accent);
  }
  ul {
    margin: 3px 0 0;
    padding: 0;
    list-style: none;
  }
  li {
    height: 25px;
  }
  .chip,
  .more {
    display: flex;
    align-items: center;
    gap: 7px;
    width: 100%;
    height: 23px;
    box-sizing: border-box;
    padding: 0 4px 0 9px;
    border-radius: 999px;
    font-size: 13px;
    text-align: left;
    white-space: nowrap;
    overflow: hidden;
  }
  .chip.plain {
    padding-left: 5px;
  }
  .more:hover {
    background: var(--raised-2);
  }
  .tickbox {
    width: 13px;
    height: 13px;
    border-width: 1.5px;
  }
  .done .title {
    color: var(--muted);
  }
  .title {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    font-weight: 500;
  }
  .time {
    flex-shrink: 0;
    padding: 0 6px;
    font-size: 12px;
    line-height: 16px;
  }
  .time:not(.capsule) {
    color: var(--text-soft);
  }
  .more {
    color: var(--muted);
    font-weight: 600;
  }
  .bars {
    position: absolute;
    inset: 0;
    pointer-events: none;
  }
  .bar {
    position: absolute;
    height: 22px;
    box-sizing: border-box;
    padding: 0 9px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 600;
    text-align: left;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    pointer-events: auto;
  }
  /* It began in a week before, or goes on in the next. */
  .bar.before {
    border-top-left-radius: 0;
    border-bottom-left-radius: 0;
  }
  .bar.after {
    border-top-right-radius: 0;
    border-bottom-right-radius: 0;
  }
  @media (prefers-reduced-motion: reduce) {
    .cell {
      transition: none;
    }
  }
</style>
