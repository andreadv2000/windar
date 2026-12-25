<script lang="ts">
import { addDays, isSameDay, parseISO } from "date-fns";
import { tick } from "svelte";
import { type AgendaRow, agendaHeading, agendaRows, type GridItem, undatedTree } from "../../calendarView";
import { type DayTask, dayKey, indexAtOffset, priorityMark } from "../../dates";
import { DRAG_PIXELS, type TaskDrag } from "../../drag";
import type { Colored } from "../../eventColors";
import { isLocked, taskPlace } from "../../github";
import { t } from "../../i18n";
import type { CalendarEvent, Task } from "../../types";
import Segmented from "./Segmented.svelte";

/**
 * The agenda or the tasks without a date, under the small calendar of the sidebar and of the widget. It
 * lies on the color `--sidebar`. A task without a date gets one by dragging it to a day of the calendar.
 */
interface Props {
  today: Date;
  now: Date;
  /** Every day the agenda lists. */
  days: Date[];
  /** Scroll the agenda to this day; a new object each time. */
  scrollRequest: { day: Date; n: number } | null;
  itemsFor: (day: Date) => { events: CalendarEvent[]; tasks: DayTask[] };
  eventColor: (event: Colored) => string;
  calendarName: (calendarId: string) => string;
  /** Empty until the projects are loaded. */
  projectName: (projectId: string) => string;
  /** Open tasks without a date, and those with one (for their subtasks). */
  undated: Task[];
  tasks: Task[];
  onnewtask: () => void;
  /** The tasks without a date come into view. */
  onundated: () => void;
  /** Give a task a date at once, or choose one in its form. */
  onschedule: (task: Task, due: Date) => void;
  onpickdate: (task: Task) => void;
  onitemmenu?: (e: MouseEvent, item: GridItem) => void;
  onvisibleday: (day: Date) => void;
  /** `day`: the one it was clicked on. */
  onevent: (event: CalendarEvent, anchor: HTMLElement, day: Date) => void;
  ontask: (task: Task, anchor: HTMLElement, day: Date) => void;
  ontoggle: (taskId: string) => void;
  /** Width of the two tabs, in pixels; they give way when there is less room. */
  tabsWidth: number;
  /** For the small calendar: where a dragged task is, and where the last one landed. */
  drag: TaskDrag;
}

let {
  today,
  now,
  days,
  scrollRequest,
  itemsFor,
  eventColor,
  calendarName,
  projectName,
  undated,
  tasks,
  onnewtask,
  onundated,
  onschedule,
  onpickdate,
  onitemmenu,
  onvisibleday,
  onevent,
  ontask,
  ontoggle,
  tabsWidth,
  drag = $bindable(),
}: Props = $props();

const undatedTasks = $derived(undatedTree(undated, tasks));
let list = $state<"agenda" | "undated">("agenda");
/** The undated task whose choice of dates is open. */
let picked = $state<string | null>(null);

function showList(next: "agenda" | "undated"): void {
  list = next;
  picked = null;
  if (next === "undated") onundated();
  else if (missed) {
    const day = missed;
    tick().then(() => scrollToDay(day, false));
  }
}

/** A day was picked elsewhere: the agenda is where it shows. */
export function showAgenda(): void {
  if (list !== "agenda") showList("agenda");
}

// ---- dragging a task without a date to a day of the small calendar ----

interface Carried {
  task: Task;
  x: number;
  y: number;
  started: boolean;
  /** The day under the pointer (its dayKey). */
  over: string | null;
}
let carried = $state.raw<Carried | null>(null);
/** The click that ends a drag is not a click (one made with the keyboard, `detail` 0, always is). */
let dropped = false;

function carry(e: PointerEvent, task: Task): void {
  dropped = false;
  if (
    e.button !== 0 ||
    task.completed ||
    isLocked(task) ||
    (e.target as Element).closest(".check, .more, .dates")
  )
    return;
  carried = { task, x: e.clientX, y: e.clientY, started: false, over: null };
}

function onpointermove(e: PointerEvent): void {
  if (!carried) return;
  if (!carried.started && Math.hypot(e.clientX - carried.x, e.clientY - carried.y) < DRAG_PIXELS) return;
  if (!carried.started) drag.landed = null;
  const cell = document.elementFromPoint(e.clientX, e.clientY)?.closest<HTMLElement>("[data-date]");
  carried = { ...carried, started: true, x: e.clientX, y: e.clientY, over: cell?.dataset.date ?? null };
  drag.dragging = true;
  drag.over = carried.over;
}

function letGo(): void {
  carried = null;
  drag.dragging = false;
  drag.over = null;
}

function onpointerup(): void {
  const done = carried;
  letGo();
  if (!done?.started) return;
  dropped = true;
  if (!done.over) return;
  drag.landed = done.over;
  picked = null;
  onschedule(done.task, parseISO(done.over));
}

function onkeydowncapture(e: KeyboardEvent): void {
  if (!carried?.started || e.key !== "Escape") return;
  e.stopPropagation();
  letGo();
  dropped = true;
}

/** The quieter line under a title. */
function about({ item, part, left }: AgendaRow): string {
  if (left) return t`Now, ${left} left`;
  if (item.kind === "task") return taskPlace(item.task, projectName);
  const where = item.event.location || calendarName(item.event.calendarId);
  return [part, where].filter(Boolean).join(" · ");
}

// ---- scrolling, kept in step with the small calendar ----

let scroller: HTMLDivElement;
let programmatic = false;
let programmaticTimer: ReturnType<typeof setTimeout> | undefined;
let frame = 0;
let scrolledOnce = false;
/** A day asked for while the agenda was out of sight. */
let missed: Date | null = null;

$effect(() => {
  const request = scrollRequest;
  if (!request) return;
  // The first jump (opening the window) is instant; later ones glide.
  tick().then(() => scrollToDay(request.day, scrolledOnce));
  scrolledOnce = true;
});

function scrollToDay(day: Date, smooth: boolean): void {
  missed = list === "agenda" ? null : day;
  if (missed) return;
  const el = scroller?.querySelector<HTMLElement>(`[data-day="${dayKey(day)}"]`);
  if (!el) return;
  const top = el.offsetTop;
  if (Math.abs(scroller.scrollTop - top) < 1) return;
  programmatic = true;
  clearTimeout(programmaticTimer);
  // Fallback in case `scrollend` never fires (e.g. the target is already at the end).
  programmaticTimer = setTimeout(endProgrammatic, smooth ? 1200 : 50);
  scroller.scrollTo({ top, behavior: smooth ? "smooth" : "instant" });
}

function endProgrammatic(): void {
  programmatic = false;
  clearTimeout(programmaticTimer);
}

function onscroll(): void {
  if (programmatic) return;
  cancelAnimationFrame(frame);
  frame = requestAnimationFrame(reportVisibleDay);
}

function onwheel(): void {
  // The user takes over: stop ignoring scroll events right away.
  if (programmatic) endProgrammatic();
}

function reportVisibleDay(): void {
  const sections = scroller.querySelectorAll<HTMLElement>("[data-day]");
  const tops = Array.from(sections, (s) => s.offsetTop);
  const i = indexAtOffset(tops, scroller.scrollTop + 4);
  if (days[i]) onvisibleday(days[i]);
}
</script>

<svelte:window {onpointermove} {onpointerup} onpointercancel={letGo} {onkeydowncapture} />

<div class="lists-panel">
  <div class="lists">
    <Segmented
      label={t("List")}
      value={list}
      options={[
        { value: "agenda", label: t("Agenda") },
        { value: "undated", label: t("No date"), note: String(undatedTasks.filter((t) => !t.task.completed).length) },
      ]}
      width={tabsWidth}
      onpick={showList}
    />
  </div>

  {#snippet check(task: Task)}
    {#if isLocked(task)}
      <span class="review" title={t("Waiting for your review")}>
        <svg viewBox="0 0 16 16" aria-hidden="true"
          ><circle cx="4" cy="3.500" r="1.700" /><circle cx="4" cy="12.500" r="1.700" /><circle
            cx="12"
            cy="12.500"
            r="1.700"
          /><path d="M4 5.200v5.600M12 10.800V6.500a2 2 0 0 0-2-2H8M9.500 2.800 7.800 4.500l1.700 1.700" /></svg
        >
      </span>
    {:else}
    <button
      class="check"
      role="checkbox"
      aria-checked={task.completed}
      aria-label={t`Complete ${task.content}`}
      onclick={() => ontoggle(task.id)}
    >
      {#if task.completed}<svg viewBox="0 0 12 12" aria-hidden="true"><path d="m2.5 6.5 2.5 2.5 4.5-5" /></svg>{/if}
    </button>
    {/if}
  {/snippet}

  {#snippet taskTitle(task: Task)}
    {@const mark = priorityMark(task.priority)}
    <span class="what">
      {#if mark}<span class="priority" style:color={mark.color}>{mark.marks}</span>{/if}{task.content}
    </span>
  {/snippet}

  {#if list === "undated"}
    <section class="undated" aria-label={t("Tasks without a date")}>
      <button class="add" onclick={onnewtask}>
        <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 3.5v13M3.5 10h13" /></svg>{t("Add a task")}
      </button>
      <ul>
        {#each undatedTasks as { task, depth } (task.id)}
          {@const open = picked === task.id && !task.completed}
          <li
            style:margin-left="{Math.min(depth, 4) * 18}px"
            oncontextmenu={(e) => onitemmenu?.(e, { kind: "task", task })}
          >
            <!-- svelte-ignore a11y_no_static_element_interactions (its dates can also be picked with the buttons) -->
            <div
              class="loose"
              class:open
              class:done={task.completed}
              class:held={carried?.started && carried.task.id === task.id}
              onpointerdown={(e) => carry(e, task)}
            >
              <div class="line">
                {@render check(task)}
                <button
                  class="text"
                  aria-expanded={isLocked(task) ? undefined : open}
                  onclick={(e) => {
                    if (isLocked(task)) ontask(task, e.currentTarget, today);
                    else if (!(e.detail > 0 && dropped)) picked = open ? null : task.id;
                  }}
                >
                  {@render taskTitle(task)}
                  <span class="about">{taskPlace(task, projectName)}</span>
                </button>
                {#if open}
                  <button class="more" aria-label={t("Details")} title={t("Details")} onclick={(e) => ontask(task, e.currentTarget, today)}>
                    <svg viewBox="0 0 12 20" aria-hidden="true"><path d="m3 3 6 7-6 7" /></svg>
                  </button>
                {/if}
              </div>
              {#if open}
                <div class="dates" role="group" aria-label={t("Give it a date")}>
                  <button onclick={() => onschedule(task, today)}>{t("Today")}</button>
                  <button onclick={() => onschedule(task, addDays(today, 1))}>{t("Tomorrow")}</button>
                  <button onclick={() => onpickdate(task)}>{t("Pick a date")}</button>
                </div>
              {/if}
            </div>
          </li>
        {:else}
          <li class="free">{t("Every task has a date")}</li>
        {/each}
      </ul>
    </section>
  {/if}

  <div
    class="agenda"
    hidden={list !== "agenda"}
    role="region"
    aria-label={t("Agenda")}
    bind:this={scroller}
    {onscroll}
    {onwheel}
    onscrollend={endProgrammatic}
  >
    {#each days as day (dayKey(day))}
      {@const rows = agendaRows(itemsFor(day), day, isSameDay(day, today) ? now : today)}
      {@const heading = agendaHeading(day, today)}
      <section class="agenda-day" data-day={dayKey(day)}>
        <h3 class:first={isSameDay(day, today)} class:empty={rows.length === 0}>
          <span class="label">{heading.label}</span>
          <span class="sub">{heading.sub}</span>
          {#if rows.length === 0}<span class="free">{t("Nothing planned")}</span>{/if}
        </h3>
        <ul>
          {#each rows as row (row.item.kind + (row.item.kind === "event" ? row.item.event.id : row.item.task.id))}
            <li oncontextmenu={(e) => onitemmenu?.(e, row.item)}>
              {#if row.item.kind === "event"}
                {@const event = row.item.event}
                {@const color = eventColor(event)}
                <button
                  class="item"
                  class:past={row.past}
                  class:now={row.left}
                  style:--color={color}
                  onclick={(e) => onevent(event, e.currentTarget, day)}
                >
                  <span class="times"><span class="from" class:quiet={row.from === t("All day|short")}>{row.from}</span><span>{row.to}</span></span>
                  <span class="mark"><span class="dot"></span></span>
                  <span class="text">
                    <span class="what">{event.title}</span>
                    <span class="about">{about(row)}</span>
                  </span>
                </button>
              {:else}
                {@const task = row.item.task}
                <div class="item" class:done={task.completed}>
                  <span class="times" class:late={row.overdue}><span class="from" class:quiet={row.from === t("All day|short")}>{row.from}</span><span>{row.to}</span></span>
                  <span class="mark">{@render check(task)}</span>
                  <button class="text" onclick={(e) => ontask(task, e.currentTarget, day)}>
                    {@render taskTitle(task)}
                    <span class="about">{about(row)}</span>
                  </button>
                </div>
              {/if}
            </li>
          {/each}
        </ul>
      </section>
    {/each}
    <div class="end-spacer"></div>
  </div>
</div>

{#if carried?.started}
  <div class="ghost" style:left="calc({carried.x}px / var(--zoom, 1) + 12px)" style:top="calc({carried.y}px / var(--zoom, 1) + 8px)">{carried.task.content}</div>
{/if}

<style>
  .lists-panel {
    display: flex;
    flex: 1;
    flex-direction: column;
    min-width: 0;
    min-height: 0;
  }
  svg {
    fill: none;
    stroke: currentColor;
    stroke-width: 1.8;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .lists {
    --rail: light-dark(#dfdfe5, #161616);
    flex-shrink: 0;
    padding: 0 16px 10px;
    border-bottom: 1px solid var(--line);
  }

  .agenda,
  .undated {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    overscroll-behavior: contain;
    padding: 0 8px;
  }
  .agenda {
    position: relative; /* offsetTop of the days is measured against this */
  }
  .agenda::-webkit-scrollbar-track,
  .review {
    width: 18px;
    flex-shrink: 0;
    color: var(--text-dim);
  }
  .review svg {
    display: block;
    width: 16px;
    height: 16px;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.4;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .undated::-webkit-scrollbar-track {
    margin-bottom: var(--corner, 0);
  }
  .undated {
    padding-block: 8px;
  }
  .agenda-day {
    padding-bottom: 6px;
  }
  .end-spacer {
    height: 60%;
  }
  h3 {
    position: sticky;
    top: 0;
    z-index: 1;
    display: flex;
    align-items: baseline;
    gap: 6px;
    margin: 0;
    padding: 11px 10px 5px;
    background: var(--sidebar);
    font-size: 14px;
    font-weight: 400;
  }
  .label {
    font-weight: 700;
  }
  h3.empty .label {
    color: var(--text-dim);
  }
  h3.first .label {
    color: var(--blue-text);
  }
  .sub {
    color: var(--muted);
  }
  .free {
    color: var(--faint);
    font-size: 13px;
  }
  h3 .free {
    margin-left: auto;
  }
  li.free {
    padding: 8px 10px;
  }
  ul {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .item {
    display: flex;
    align-items: flex-start;
    gap: 4px;
    width: 100%;
    padding: 6px 10px;
    border-radius: 10px;
    text-align: left;
    box-sizing: border-box;
  }
  .item:hover,
  .loose:hover,
  .loose.open,
  .add:hover {
    background: var(--raised);
  }
  .item.now {
    background: color-mix(in srgb, var(--color) 20%, var(--sidebar));
  }
  .item.now:hover {
    background: color-mix(in srgb, var(--color) 28%, var(--sidebar));
  }
  .times {
    display: flex;
    flex-direction: column;
    flex-shrink: 0;
    width: 58px;
    font-size: 13px;
    line-height: 20px;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
    color: var(--muted);
  }
  .from {
    color: var(--text-soft);
  }
  .from.quiet,
  .past .from,
  .done .from {
    color: var(--muted);
  }
  .late .from {
    color: var(--red-text);
  }
  .mark {
    flex-shrink: 0;
    width: 23px;
    padding-top: 1px;
  }
  .item .dot {
    display: block;
    width: 10px;
    height: 10px;
    margin: 4px 0 0 3px;
    border-radius: 50%;
    background: var(--color);
  }
  .past .dot {
    opacity: 0.55;
  }
  .text {
    display: flex;
    flex: 1;
    flex-direction: column;
    min-width: 0;
    text-align: left;
  }
  .what {
    display: -webkit-box;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    overflow: hidden;
    overflow-wrap: anywhere;
    font-size: 15px;
    font-weight: 600;
    line-height: 20px;
  }
  .about {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-size: 13px;
    line-height: 19px;
    color: var(--muted);
  }
  .now .about {
    color: var(--red-text);
    font-weight: 600;
  }
  .past .what,
  .done .what {
    color: var(--muted);
  }
  .done .what {
    text-decoration: line-through;
  }
  .priority {
    margin-right: 5px;
    font-weight: 800;
    letter-spacing: 0.02em;
  }
  .done .priority {
    color: inherit !important;
  }
  .check {
    flex-shrink: 0;
    width: 17px;
    height: 17px;
    margin-top: 1px;
    padding: 0;
    display: grid;
    place-items: center;
    border: 1.5px solid #e5483c;
    border-radius: 4px;
    color: white;
  }
  .done .check {
    background: #e5483c;
  }
  .check svg {
    width: 11px;
    height: 11px;
    stroke-width: 2;
  }

  .add {
    display: flex;
    align-items: center;
    gap: 11px;
    width: 100%;
    height: 42px;
    padding: 0 10px;
    border-radius: 10px;
    color: var(--red-text);
    font-size: 15px;
    font-weight: 600;
  }
  .add svg {
    width: 17px;
    height: 17px;
    stroke-width: 2.2;
  }
  .loose {
    padding: 7px 10px;
    border-radius: 10px;
  }
  .loose.held {
    opacity: 0.4;
  }
  .ghost {
    position: fixed;
    z-index: 50;
    max-width: 220px;
    padding: 7px 13px;
    border-radius: 10px;
    background: var(--accent);
    color: var(--on-accent);
    box-shadow: 0 10px 24px rgb(0 0 0 / 0.3);
    font-size: 14px;
    font-weight: 600;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    pointer-events: none;
    rotate: -2deg;
  }
  .line {
    display: flex;
    align-items: flex-start;
    gap: 11px;
  }
  .more {
    flex-shrink: 0;
    display: grid;
    place-items: center;
    width: 28px;
    height: 28px;
    border-radius: 50%;
    color: var(--muted);
  }
  .more:hover {
    background: var(--raised-2);
    color: var(--text);
  }
  .more svg {
    width: 8px;
    height: 13px;
  }
  .dates {
    display: flex;
    gap: 6px;
    padding: 8px 0 3px;
  }
  .dates button {
    height: 32px;
    padding: 0 13px;
    border-radius: 999px;
    background: var(--raised-2);
    font-size: 13px;
    font-weight: 600;
    white-space: nowrap;
  }
  .dates button:hover {
    background: var(--raised-3);
  }
</style>
