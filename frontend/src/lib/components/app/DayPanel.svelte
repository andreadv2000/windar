<script lang="ts">
import { startOfDay } from "date-fns";
import { type GridItem, isAllDayLike, lengthText } from "../../calendarView";
import { eventsOnDay, taskLabel, tasksOnDay } from "../../dates";
import type { Colored } from "../../eventColors";
import { t } from "../../i18n";
import type { CalendarEvent, Task } from "../../types";
import { type HourWindow, shortTime, spanTime } from "../../viewLayout";

/** Beside the hours of the Day view: what is on now, what comes next, the day's tasks and its free time. */
interface Props {
  day: Date;
  today: Date;
  now: Date;
  events: CalendarEvent[];
  tasks: Task[];
  gaps: HourWindow[];
  /** The hour that free time is counted to, in minutes after midnight. */
  until: number;
  selectedId: string | null;
  eventColor: (event: Colored) => string;
  onevent: (event: CalendarEvent, anchor: HTMLElement) => void;
  ontask: (task: Task, anchor: HTMLElement) => void;
  ontoggle: (taskId: string) => void;
  /** A task is taken, to be dropped on the hours. */
  ongrab: (e: PointerEvent, task: Task) => void;
  onmenu: (e: MouseEvent, item: GridItem) => void;
}

let {
  day,
  today,
  now,
  events,
  tasks,
  gaps,
  until,
  selectedId,
  eventColor,
  onevent,
  ontask,
  ontoggle,
  ongrab,
  onmenu,
}: Props = $props();

const isToday = $derived(startOfDay(day).getTime() === startOfDay(today).getTime());
/** Today, what is still to come or on; of another day, everything. */
const coming = $derived(
  eventsOnDay(events, day).filter((e) => !isAllDayLike(e) && (!isToday || e.end > now)),
);
const first = $derived(coming[0]);
const rest = $derived(coming.slice(1));
const on = $derived(isToday && first !== undefined && first.start <= now);
const part = $derived(
  on ? (now.getTime() - first.start.getTime()) / (first.end.getTime() - first.start.getTime()) : 0,
);
const due = $derived(tasksOnDay(tasks, day, today));
const done = $derived(due.filter((d) => d.task.completed).length);
const free = $derived(gaps.reduce((sum, g) => sum + g.to - g.from, 0));
const midnight = $derived(new Date(day.getFullYear(), day.getMonth(), day.getDate(), 0, until));

const away = (event: CalendarEvent) =>
  !isToday
    ? ""
    : event.start <= now
      ? t`${lengthText(event.end.getTime() - now.getTime())} left`
      : t`in ${lengthText(event.start.getTime() - now.getTime())}`;
const RING = 2 * Math.PI * 23;
</script>

<aside aria-label={t("The day at a glance")}>
  <h3>{on ? t("Now") : isToday ? t("Next|event") : t("First")}</h3>
  {#if first}
    <button
      class="card glass"
      class:selected={selectedId === first.id}
      style:--c={eventColor(first)}
      onclick={(e) => onevent(first, e.currentTarget)}
      oncontextmenu={(e) => onmenu(e, { kind: "event", event: first })}
    >
      {#if on}
        <svg width="54" height="54" viewBox="0 0 54 54" aria-hidden="true">
          <circle cx="27" cy="27" r="23" opacity="0.28" />
          <circle cx="27" cy="27" r="23" stroke-dasharray={RING} stroke-dashoffset={RING * (1 - part)} transform="rotate(-90 27 27)" />
        </svg>
      {/if}
      <span class="what">
        <strong>{first.title}</strong>
        <span class="sub">
          {on
            ? t`${lengthText(first.end.getTime() - now.getTime())} left · until ${shortTime(first.end)}`
            : [away(first), spanTime(first.start, first.end)].filter(Boolean).join(" · ")}
        </span>
        {#if first.location}<span class="sub">{first.location}</span>{/if}
      </span>
    </button>
  {:else}
    <p>{isToday ? t("Nothing else today") : t("Nothing planned")}</p>
  {/if}

  {#if rest.length}
    <h3>{on ? t("Next|event") : t("Then")}</h3>
    {#each rest as event (event.id)}
      <button
        class="row"
        class:selected={selectedId === event.id}
        style:--c={eventColor(event)}
        onclick={(e) => onevent(event, e.currentTarget)}
        oncontextmenu={(e) => onmenu(e, { kind: "event", event })}
      >
        <span class="tint"></span>
        <span class="what">
          <span class="name">{event.title}</span>
          <span class="sub">{[spanTime(event.start, event.end), event.location].filter(Boolean).join(" · ")}</span>
        </span>
        <span class="aside">{away(event)}</span>
      </button>
    {/each}
  {/if}

  <h3>{t("Tasks")}<span class="aside">{due.length ? t`${done} of ${due.length} done` : t("None|task")}</span></h3>
  {#each due as { task, overdue } (task.id)}
    <div
      class="row task"
      class:done={task.completed}
      class:high={task.priority === 4}
      class:selected={selectedId === task.id}
      role="presentation"
      onpointerdown={(e) => ongrab(e, task)}
      oncontextmenu={(e) => onmenu(e, { kind: "task", task })}
    >
      <button
        class="check"
        role="checkbox"
        aria-checked={task.completed}
        aria-label={t`Complete ${task.content}`}
        onclick={() => ontoggle(task.id)}
      ><svg viewBox="0 0 16 16" aria-hidden="true"><path d="m3 8.5 3.300 3.300L13 4.800" /></svg></button>
      <button class="name" aria-label={taskLabel(task)} onclick={(e) => ontask(task, e.currentTarget)}>{task.content}</button>
      <span class="aside" class:overdue>{overdue ? t("Overdue") : task.dueTime ? shortTime(task.dueTime) : ""}</span>
    </div>
  {/each}

  {#if day >= startOfDay(today)}
    <h3>{t("Free time")}</h3>
    <p>
      {free
        ? t`${lengthText(free * 60_000)} until ${shortTime(midnight)}`
        : t`No free hour until ${shortTime(midnight)}`}
    </p>
  {/if}
</aside>

<style>
  aside {
    min-width: 0;
    box-sizing: border-box;
    padding: 18px;
    border-left: 1px solid var(--line);
    overflow: hidden auto;
  }
  h3 {
    display: flex;
    margin: 20px 4px 8px;
    font-size: 13px;
    font-weight: 600;
    color: var(--muted);
  }
  h3:first-child {
    margin-top: 0;
  }
  p {
    margin: 0;
    padding: 0 6px;
    font-size: 14px;
  }
  button {
    text-align: left;
  }
  .card,
  .row {
    width: 100%;
    box-sizing: border-box;
    display: flex;
    align-items: center;
  }
  .card {
    gap: 16px;
    padding: 15px;
    border-radius: 14px;
  }
  .card svg {
    flex-shrink: 0;
    fill: none;
    stroke: var(--c);
    stroke-width: 5;
    stroke-linecap: round;
  }
  .card circle {
    transition: stroke-dashoffset 600ms ease;
  }
  .what {
    display: grid;
    flex: 1;
    min-width: 0;
    gap: 2px;
  }
  strong {
    font-size: 17px;
    overflow-wrap: anywhere;
  }
  .sub {
    font-size: 13px;
    color: var(--text-soft);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .card .sub {
    white-space: normal;
    overflow-wrap: anywhere;
  }
  .row {
    gap: 12px;
    min-height: 46px;
    padding: 3px 6px;
    border-radius: 10px;
    font-size: 14px;
  }
  .row:hover {
    background: var(--raised);
  }
  .row .sub {
    color: var(--text-dim);
  }
  .tint {
    flex-shrink: 0;
    width: 4px;
    height: 30px;
    border-radius: 2px;
    background: var(--c);
  }
  .name {
    min-width: 0;
    font-size: 14px;
    font-weight: 600;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .aside {
    flex-shrink: 0;
    margin-left: auto;
    font-size: 13px;
    font-weight: 400;
    color: var(--muted);
    white-space: nowrap;
  }
  .overdue {
    color: var(--red-text);
  }
  .task {
    --c: #e5483c;
    min-height: 38px;
    gap: 11px;
  }
  .task .name {
    flex: 1;
    align-self: stretch;
    font-weight: 500;
  }
  .done .name {
    color: var(--muted);
  }
  .check {
    display: grid;
    place-items: center;
    flex-shrink: 0;
    width: 17px;
    height: 17px;
    box-sizing: border-box;
    border: 2px solid var(--muted);
    border-radius: 50%;
    transition: background 180ms ease;
  }
  .check svg {
    width: 11px;
    height: 11px;
    fill: none;
    stroke: #ffffff;
    stroke-width: 2.6;
    stroke-linecap: round;
    stroke-linejoin: round;
    stroke-dasharray: 16;
    stroke-dashoffset: 16;
    transition: stroke-dashoffset 220ms ease;
  }
  .high .check {
    border-color: var(--glass-alert);
  }
  .done .check {
    border-color: #23874b;
    background: #23874b;
  }
  .done .check svg {
    stroke-dashoffset: 0;
  }
  .selected {
    outline: 2px solid light-dark(
      color-mix(in srgb, var(--c) 70%, black),
      color-mix(in srgb, var(--c) 70%, white)
    );
    outline-offset: -2px;
  }
  @media (prefers-reduced-motion: reduce) {
    .card circle,
    .check,
    .check svg {
      transition: none;
    }
  }
</style>
