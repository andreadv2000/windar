<script lang="ts">
import type { GridItem, ViewMode } from "../../calendarView";
import type { DayTask } from "../../dates";
import type { TaskDrag } from "../../drag";
import type { Colored } from "../../eventColors";
import { t } from "../../i18n";
import { withKeys } from "../../shortcut";
import type { CalendarEvent, DateRange, Task } from "../../types";
import AgendaPanel from "./AgendaPanel.svelte";
import Logo from "./Logo.svelte";
import MiniMonth from "./MiniMonth.svelte";

/**
 * Left column: the menu icon, name and "+", the small calendar (a month, or folded to one week), and
 * below it the agenda or the tasks without a date. The calendar and the agenda move together: scrolling
 * the agenda moves the calendar's month, and picking a day or month in the calendar scrolls the agenda.
 */
interface Props {
  today: Date;
  now: Date;
  cursor: Date;
  mode: ViewMode;
  miniMonth: Date;
  /** The day at the top of the agenda. */
  focus: Date;
  /** Every day the agenda lists. */
  days: Date[];
  /** Scroll the agenda to this day; a new object each time. */
  scrollRequest: { day: Date; n: number } | null;
  itemsFor: (day: Date) => { events: CalendarEvent[]; tasks: DayTask[] };
  /** Every loaded event, and the days they were loaded for. */
  events: CalendarEvent[];
  loaded: DateRange | null;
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
  onitemmenu: (e: MouseEvent, item: GridItem) => void;
  /** The side menu, which slides over this column under its first row. */
  menuOpen: boolean;
  menuButton?: HTMLButtonElement;
  onnew: () => void;
  onstep: (delta: number, unit: "month" | "week") => void;
  ontoday: () => void;
  onpick: (day: Date) => void;
  onmonth: (month: Date) => void;
  /** The small calendar shows the months of this year; null: it shows days. */
  onyear: (year: number | null) => void;
  onvisibleday: (day: Date) => void;
  onevent: (event: CalendarEvent, anchor: HTMLElement) => void;
  ontask: (task: Task, anchor: HTMLElement) => void;
  ontoggle: (taskId: string) => void;
  /** `byKey`: with the keyboard. */
  onmenu: (byKey: boolean) => void;
}

let {
  today,
  now,
  cursor,
  mode,
  miniMonth,
  focus,
  days,
  scrollRequest,
  itemsFor,
  events,
  loaded,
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
  menuOpen,
  menuButton = $bindable(),
  onnew,
  onstep,
  ontoday,
  onpick,
  onmonth,
  onyear,
  onvisibleday,
  onevent,
  ontask,
  ontoggle,
  onmenu,
}: Props = $props();

let panel: AgendaPanel;
let drag = $state<TaskDrag>({ over: null, landed: null, dragging: false });

function pickDay(day: Date): void {
  panel.showAgenda();
  onpick(day);
}
</script>

<aside class="sidebar" class:carrying={drag.dragging}>
  <div class="brand titlebar">
    <button
      class="menu"
      class:open={menuOpen}
      aria-label={t("Menu")}
      title={t("Menu")}
      aria-expanded={menuOpen}
      bind:this={menuButton}
      onclick={(e) => onmenu(e.detail === 0)}
    >
      <span aria-hidden="true"></span><span aria-hidden="true"></span><span aria-hidden="true"></span>
    </button>
    <Logo size={30} />
    <span class="name">Windar</span>
    <button class="new" aria-label={t("New event or task")} title={withKeys(t("New event or task"), "app-new")} onclick={onnew}>
      <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 3.5v13M3.5 10h13" /></svg>
    </button>
  </div>

  <MiniMonth
    {today}
    {now}
    {cursor}
    {mode}
    month={miniMonth}
    {focus}
    {itemsFor}
    {events}
    {loaded}
    {eventColor}
    over={drag.over}
    landed={drag.landed}
    dragging={drag.dragging}
    {onstep}
    {ontoday}
    onpick={pickDay}
    {onmonth}
    {onyear}
  />

  <AgendaPanel
    bind:this={panel}
    bind:drag
    {today}
    {now}
    {days}
    {scrollRequest}
    {itemsFor}
    {eventColor}
    {calendarName}
    {projectName}
    {undated}
    {tasks}
    {onnewtask}
    {onundated}
    {onschedule}
    {onpickdate}
    {onitemmenu}
    {onvisibleday}
    {onevent}
    {ontask}
    {ontoggle}
    tabsWidth={308}
  />
</aside>

<style>
  .sidebar {
    display: flex;
    flex-direction: column;
    min-height: 0;
    background: var(--sidebar);
    border-right: 1px solid var(--line);
  }
  svg {
    fill: none;
    stroke: currentColor;
    stroke-width: 1.8;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
    height: 72px;
    box-sizing: border-box;
    padding: 0 16px 0 18px;
    flex-shrink: 0;
  }
  .name {
    flex: 1;
    font-size: 19px;
    font-weight: 700;
  }
  .menu {
    position: relative;
    width: 40px;
    height: 40px;
    flex-shrink: 0;
    border-radius: 50%;
    background: var(--raised);
    transition: background 160ms ease;
  }
  .menu:hover,
  .menu.open {
    background: var(--raised-2);
  }
  /* Three lines that turn into a cross. */
  .menu span {
    position: absolute;
    top: 19px;
    left: 11px;
    width: 18px;
    height: 2px;
    border-radius: 1px;
    background: var(--text);
    transition:
      transform 300ms cubic-bezier(0.3, 1.35, 0.5, 1),
      opacity 160ms ease;
  }
  .menu span:first-child {
    transform: translateY(-6px);
  }
  .menu span:last-child {
    transform: translateY(6px);
  }
  .menu.open span:first-child {
    transform: rotate(45deg);
  }
  .menu.open span:nth-child(2) {
    opacity: 0;
  }
  .menu.open span:last-child {
    transform: rotate(-45deg);
  }
  @media (prefers-reduced-motion: reduce) {
    .menu,
    .menu span {
      transition: none;
    }
  }
  .new {
    width: 44px;
    height: 44px;
    display: grid;
    place-items: center;
    border: 1px solid var(--soft-edge);
    border-radius: 50%;
    background: var(--soft);
    color: var(--soft-text);
  }
  .new:hover {
    background: var(--soft-hover);
  }
  .new svg {
    width: 20px;
    height: 20px;
    stroke-width: 2.2;
  }

  .carrying,
  .carrying :global(*) {
    cursor: grabbing !important;
  }
</style>
