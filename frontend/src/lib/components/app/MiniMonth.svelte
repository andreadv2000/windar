<script lang="ts">
import { addDays, endOfYear, getISOWeek, isSameDay, isSameMonth, startOfWeek } from "date-fns";
import { untrack } from "svelte";
import { cubicOut } from "svelte/easing";
import { prefersReducedMotion } from "svelte/motion";
import { agendaRows, covers, type ViewMode, viewRange } from "../../calendarView";
import { type DayTask, dayKey, monthWeeks, weekdayLabels, weekOptions } from "../../dates";
import type { Colored } from "../../eventColors";
import { format, t } from "../../i18n";
import { barWidth, type DayLoad, dayLoad, hoursText, monthBars, weekText } from "../../miniMonth";
import type { CalendarEvent, DateRange } from "../../types";

/**
 * The sidebar's small calendar. Under each day a bar as long as the day is full; pointing at a day shows
 * what is on it; the title opens the twelve months; the line below sums up the week and folds the month.
 */
interface Props {
  today: Date;
  now: Date;
  cursor: Date;
  mode: ViewMode;
  /** The month shown. */
  month: Date;
  /** The day at the top of the agenda. */
  focus: Date;
  itemsFor: (day: Date) => { events: CalendarEvent[]; tasks: DayTask[] };
  /** Every loaded event, for the months, and the days they were loaded for. */
  events: CalendarEvent[];
  loaded: DateRange | null;
  eventColor: (event: Colored) => string;
  /** The day (its dayKey) a task is being dragged over, and the one it was dropped on. */
  over: string | null;
  landed: string | null;
  /** A task is being dragged. */
  dragging: boolean;
  onstep: (delta: number, unit: "month" | "week") => void;
  ontoday: () => void;
  onpick: (day: Date) => void;
  onmonth: (month: Date) => void;
  /** The year whose months are on show, to load it; null when they are put away. */
  onyear: (year: number | null) => void;
  /** The day pointed at, or null: whoever asks for it shows what is on it, and no card opens here. */
  onhover?: (day: Date | null) => void;
  /** Only the week of the agenda's day is shown. */
  folded?: boolean;
}

let {
  today,
  now,
  cursor,
  mode,
  month,
  focus,
  itemsFor,
  events,
  loaded,
  eventColor,
  over,
  landed,
  dragging,
  onstep,
  ontoday,
  onpick,
  onmonth,
  onyear,
  onhover,
  folded = $bindable(false),
}: Props = $props();

const ROW = 42;
const WEEKDAYS = 22;
const PICKER = 234;
const SLIDE_PIXELS = 56;
/** The pointer has to rest on a day this long. */
const CARD_DELAY_MS = 220;
const CARD_ROWS = 7;
const CARD_WIDTH = 256;
/** One notch of the wheel is one month, however long it spins. */
const WHEEL_REST_MS = 320;

const weeks = $derived(monthWeeks(month));
const shown = $derived(viewRange(mode, cursor));

const unit = $derived(folded ? "week" : "month");
const focusWeek = $derived(
  Math.max(
    0,
    weeks.findIndex((week) => week.some((day) => isSameDay(day, focus))),
  ),
);
const rows = $derived(folded ? 1 : weeks.length);

const known = (day: Date) => covers(loaded, { start: day, end: addDays(day, 1) });
const loadOf = (day: Date): DayLoad => dayLoad(itemsFor(day), day, eventColor);
const loads = $derived(new Map(weeks.flat().map((day) => [dayKey(day), loadOf(day)])));

/** The week on screen in the Week view is shaded. */
const shadedWeek = $derived(
  mode === "week" || mode === "workweek"
    ? weeks.findIndex((w) => w.some((d) => d >= shown.start && d < shown.end))
    : -1,
);

const week = $derived.by(() => {
  const first = startOfWeek(focus, weekOptions());
  const days = Array.from({ length: 7 }, (_, i) => addDays(first, i));
  const thursday = days.find((d) => d.getDay() === 4) as Date; // the day that numbers an ISO week
  return {
    number: getISOWeek(thursday),
    text: covers(loaded, { start: first, end: addDays(first, 7) }) ? weekText(days.map(loadOf)) : "",
  };
});

function stepLabel(delta: number, by: "week" | "month" | "year"): string {
  if (by === "week") return delta < 0 ? t("Previous week") : t("Next week");
  if (by === "month") return delta < 0 ? t("Previous month") : t("Next month");
  return delta < 0 ? t("Previous year") : t("Next year");
}

function describe(day: Date): string {
  const load = loads.get(dayKey(day));
  const parts = [format(day, "EEEE, MMMM d")];
  if (load?.hours) parts.push(t`${hoursText(load.hours)} planned`);
  if (load?.due) parts.push(t`${load.due} due`);
  return parts.join(", ");
}

// ---- the month slides in from where it comes ----

let direction = 0;
let before = untrack(() => month);
$effect.pre(() => {
  if (+month === +before) return;
  direction = month > before ? 1 : -1;
  before = month;
  untrack(hideCard);
});

function slide(_node: Element) {
  const from = direction * SLIDE_PIXELS;
  return {
    duration: prefersReducedMotion.current ? 0 : 340,
    easing: cubicOut,
    css: (t: number, u: number) => `opacity: ${t}; transform: translateX(${from * u}px)`,
  };
}

let wheeled = 0;
function onwheel(e: WheelEvent): void {
  if (e.ctrlKey || Math.abs(e.deltaY) < 4 || e.timeStamp - wheeled < WHEEL_REST_MS) return;
  wheeled = e.timeStamp;
  step(e.deltaY > 0 ? 1 : -1);
}

function step(delta: number): void {
  if (year === null) onstep(delta, unit);
  else openYear(year + delta);
}

// ---- the twelve months, in place of the days ----

/** The year on show; null: the days are. */
let year = $state<number | null>(null);
/** Kept while the months fade out. */
let lastYear = $state(untrack(() => month.getFullYear()));
const bars = $derived(monthBars(events, lastYear));
const yearKnown = $derived(
  covers(loaded, { start: new Date(lastYear, 0, 1), end: endOfYear(new Date(lastYear, 0, 1)) }),
);

function openYear(next: number | null): void {
  year = next;
  if (next !== null) lastYear = next;
  hideCard();
  onyear(next);
}

function pickMonth(index: number): void {
  const picked = new Date(lastYear, index, 1);
  openYear(null);
  folded = false;
  onmonth(picked);
}

function onkeydowncapture(e: KeyboardEvent): void {
  if (e.key !== "Escape" || year === null) return;
  e.stopPropagation();
  openYear(null);
}

// ---- what is on the day under the pointer ----

let card = $state<{ day: Date; left: number; top: number } | null>(null);
let cardHeight = $state(0);
let timer: ReturnType<typeof setTimeout> | undefined;
$effect(() => () => clearTimeout(timer));

const cardRows = $derived(
  card ? agendaRows(itemsFor(card.day), card.day, isSameDay(card.day, today) ? now : today) : [],
);
const cardHours = $derived(card ? loadOf(card.day).hours : 0);

function showCard(day: Date, cell: HTMLElement): void {
  clearTimeout(timer);
  if (dragging) return;
  if (onhover) {
    onhover(day);
    return;
  }
  const open = () => {
    const box = cell.getBoundingClientRect();
    const edge = cell.closest(".mini")?.getBoundingClientRect().right ?? box.right;
    card = { day, left: edge + 8, top: box.top - 8 };
  };
  // Once one is open, the next ones follow the pointer at once.
  if (card) open();
  else timer = setTimeout(open, CARD_DELAY_MS);
}

function hideCard(): void {
  clearTimeout(timer);
  card = null;
  onhover?.(null);
}

$effect(() => {
  if (dragging) untrack(hideCard);
});
</script>

<svelte:window {onkeydowncapture} />

<section class="mini" aria-label={t("Month")}>
  <header>
    <h2>
      <button
        class="title"
        aria-expanded={year !== null}
        title={t("Choose a month")}
        onclick={() => openYear(year === null ? month.getFullYear() : null)}
      >
        {year === null ? format(month, "MMMM") : ""}
        <span class="year">{year ?? format(month, "yyyy")}</span>
        <svg viewBox="0 0 16 9" aria-hidden="true"><path d="m2 1.5 6 6 6-6" /></svg>
      </button>
    </h2>
    {#if !isSameDay(focus, today)}
      <button
        class="to-today"
        onclick={() => {
          openYear(null);
          ontoday();
        }}>{t("Today")}</button
      >
    {/if}
    {#each [-1, 1] as delta (delta)}
      {@const label = stepLabel(delta, year === null ? unit : "year")}
      <button class="arrow" aria-label={label} title={label} onclick={() => step(delta)}>
        <svg viewBox="0 0 12 20" aria-hidden="true"><path d={delta < 0 ? "M9 3 3 10l6 7" : "m3 3 6 7-6 7"} /></svg>
      </button>
    {/each}
  </header>

  <!-- svelte-ignore a11y_no_static_element_interactions (the arrows do the same) -->
  <div
    class="stage"
    style:height="{year === null ? WEEKDAYS + rows * ROW : PICKER}px"
    {onwheel}
    onpointerleave={hideCard}
  >
    <div class="face days" class:away={year !== null} inert={year !== null}>
      <div class="weekdays" aria-hidden="true">
        {#each weekdayLabels("EEE") as wd (wd)}<span>{wd}</span>{/each}
      </div>
      <div class="weeks" style:height="{rows * ROW}px">
        <div class="roll" style:transform="translateY({folded ? -focusWeek * ROW : 0}px)">
          {#key +month}
            <div in:slide>
              <div
                class="shade"
                class:none={shadedWeek < 0 || folded}
                style:top="{Math.max(0, shadedWeek) * ROW}px"
              ></div>
              {#each weeks as days, i (days[0].getTime())}
                <div class="week" inert={folded && i !== focusWeek}>
                  {#each days as day (day.getTime())}
                    {@const key = dayKey(day)}
                    {@const load = loads.get(key)}
                    {@const isToday = isSameDay(day, today)}
                    <button
                      class="day"
                      class:other={!folded && !isSameMonth(day, month)}
                      class:past={day < today && !isToday}
                      class:is-today={isToday}
                      class:picked={isSameDay(day, focus)}
                      class:over={over === key}
                      class:landed={landed === key}
                      data-date={key}
                      aria-label={describe(day)}
                      onclick={() => {
                        hideCard();
                        onpick(day);
                      }}
                      onpointerenter={(e) => showCard(day, e.currentTarget)}
                      onfocus={(e) => e.currentTarget.matches(":focus-visible") && showCard(day, e.currentTarget)}
                      onblur={hideCard}
                    >
                      <span class="num">{format(day, "d")}</span>
                      {#if load}
                        <span class="load" aria-hidden="true">
                          {#if load.parts.length > 0}
                            <span class="bar" style:width="{barWidth(load.hours)}px">
                              {#each load.parts as part (part.color)}
                                <span class="tint" style:--c={part.color} style:flex-grow={Math.max(part.hours, 0.25)}></span>
                              {/each}
                            </span>
                          {:else if load.allDay}
                            <span class="bar whole tint" style:--c={load.allDay}></span>
                          {/if}
                          {#if load.due > 0}<span class="due"></span>{/if}
                        </span>
                      {/if}
                    </button>
                  {/each}
                </div>
              {/each}
            </div>
          {/key}
        </div>
      </div>
    </div>

    <div class="face months" class:away={year === null} inert={year === null}>
      {#each bars as bar, i (i)}
        {@const first = new Date(lastYear, i, 1)}
        <button
          class="month"
          class:current={isSameMonth(first, today)}
          class:picked={isSameMonth(first, month)}
          aria-label={format(first, "MMMM yyyy")}
          aria-current={isSameMonth(first, month) ? "date" : undefined}
          onclick={() => pickMonth(i)}
        >
          {format(first, "MMM")}
          <span class="month-bar" style:width="{yearKnown || known(first) ? bar : 0}px"></span>
        </button>
      {/each}
    </div>
  </div>

  <button
    class="fold"
    aria-expanded={!folded}
    title={folded ? t("Show the whole month") : t("Show one week")}
    onclick={() => {
      if (year !== null) openYear(null);
      folded = !folded;
    }}
  >
    <b>{t`Week ${week.number}`}</b>
    <span class="sum">{week.text}</span>
    <svg viewBox="0 0 16 8" aria-hidden="true"><path d="m2 6.5 6-5 6 5" /></svg>
  </button>
</section>

{#if card}
  <div
    class="card"
    role="tooltip"
    bind:clientHeight={cardHeight}
    style:left="{card.left}px"
    style:top="{Math.max(8, Math.min(card.top, window.innerHeight - cardHeight - 10))}px"
    style:width="{CARD_WIDTH}px"
  >
    <p class="when">
      <strong>{format(card.day, "EEE, MMM d")}</strong>
      <span>{cardHours ? t`${hoursText(cardHours)} planned` : ""}</span>
    </p>
    {#each cardRows.slice(0, CARD_ROWS) as row (row.item.kind + (row.item.kind === "event" ? row.item.event.id : row.item.task.id))}
      <p class="line" class:done={row.item.kind === "task" && row.item.task.completed}>
        <span class="from" class:late={row.overdue}>{row.from === t("Until") ? `– ${row.to}` : row.from}</span>
        {#if row.item.kind === "event"}
          <span class="dot tint" style:--c={eventColor(row.item.event)}></span>
          <span class="what">{row.item.event.title}</span>
        {:else}
          <span class="due"></span>
          <span class="what">{row.item.task.content}</span>
        {/if}
      </p>
    {:else}
      <p class="line none">{known(card.day) ? t("Nothing planned") : t("Not loaded yet")}</p>
    {/each}
    {#if cardRows.length > CARD_ROWS}<p class="line none">{t`+${cardRows.length - CARD_ROWS} more`}</p>{/if}
  </div>
{/if}

<style>
  .mini {
    --soft: 340ms cubic-bezier(0.2, 0.8, 0.2, 1);
    --spring: 320ms cubic-bezier(0.3, 1.35, 0.5, 1);
    padding: 0 16px;
    flex-shrink: 0;
  }
  svg {
    fill: none;
    stroke: currentColor;
    stroke-width: 2.2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  header {
    display: flex;
    align-items: center;
    gap: 2px;
    height: 40px;
    box-sizing: border-box;
    padding-bottom: 6px;
  }
  h2 {
    flex: 1;
    min-width: 0;
    margin: 0;
    font-size: 22px;
  }
  .title {
    display: flex;
    align-items: center;
    gap: 6px;
    height: 34px;
    padding: 0 8px 0 6px;
    border-radius: 10px;
    font-family: var(--font-display);
    font-weight: 700;
    line-height: 1;
    white-space: nowrap;
    transition: background 140ms ease;
  }
  .title:hover,
  .title[aria-expanded="true"] {
    background: var(--raised);
  }
  .title svg {
    width: 11px;
    height: 7px;
    margin-left: 1px;
    stroke-width: 2.4;
    color: var(--muted);
    transition: transform var(--spring);
  }
  .title[aria-expanded="true"] svg {
    transform: rotate(180deg);
  }
  .year {
    color: var(--accent);
  }
  .to-today {
    height: 28px;
    padding: 0 10px;
    border-radius: 999px;
    background: var(--raised);
    font-size: 13px;
  }
  .to-today:hover {
    background: var(--raised-2);
  }
  .arrow {
    width: 28px;
    height: 32px;
    display: grid;
    place-items: center;
    flex-shrink: 0;
    border-radius: 999px;
  }
  .arrow:hover {
    background: var(--raised);
  }
  .arrow svg {
    width: 9px;
    height: 15px;
  }

  .stage {
    position: relative;
    overflow: hidden;
    transition: height var(--soft);
  }
  .face {
    position: absolute;
    inset: 0 0 auto;
    transition:
      opacity 200ms ease,
      transform var(--soft);
  }
  .face.away {
    opacity: 0;
    pointer-events: none;
  }
  .days.away {
    transform: scale(0.92);
  }
  .months.away {
    transform: scale(1.06);
  }
  .weekdays,
  .week {
    display: grid;
    grid-template-columns: repeat(7, minmax(0, 1fr));
  }
  .weekdays span {
    height: 22px;
    text-align: center;
    font-size: 12px;
    color: var(--muted);
  }
  .weeks {
    overflow: hidden;
    transition: height var(--soft);
  }
  .roll {
    transition: transform var(--soft);
  }
  .roll > div {
    position: relative;
  }
  .shade {
    position: absolute;
    left: 0;
    right: 0;
    height: 42px;
    border-radius: 12px;
    background: var(--raised);
    transition:
      top var(--soft),
      opacity 200ms ease;
  }
  .shade.none {
    opacity: 0;
  }
  .day {
    position: relative;
    height: 42px;
    display: flex;
    flex-direction: column;
    align-items: center;
    font-size: 15px;
    font-variant-numeric: tabular-nums;
  }
  /* The ring of the keyboard focus would be cut off outside. */
  .day:focus-visible {
    outline-offset: -2px;
    border-radius: 10px;
  }
  .num {
    width: 27px;
    height: 27px;
    margin-top: 3px;
    display: grid;
    place-items: center;
    border-radius: 50%;
    transition:
      background 140ms ease,
      color 140ms ease,
      transform var(--spring);
  }
  .day:hover .num {
    background: var(--raised-2);
  }
  .past {
    color: var(--text-dim);
  }
  .other {
    color: var(--off-text);
  }
  .picked .num,
  .picked:hover .num {
    background: var(--text);
    color: var(--sidebar);
    font-weight: 700;
  }
  .is-today .num,
  .is-today:hover .num {
    background: var(--day-mark);
    color: var(--on-accent);
    font-weight: 700;
  }
  .is-today.picked .num {
    box-shadow:
      0 0 0 1.5px var(--sidebar),
      0 0 0 3px var(--text);
  }
  .over .num,
  .over:hover .num {
    background: var(--accent);
    color: var(--on-accent);
    transform: scale(1.2);
  }
  .load {
    height: 6px;
    margin-top: 4px;
    display: flex;
    align-items: center;
    gap: 3px;
  }
  .past .load,
  .other .load {
    opacity: 0.6;
  }
  .bar {
    height: 4px;
    display: flex;
    gap: 1px;
    border-radius: 2px;
    overflow: hidden;
    transition: width var(--spring);
  }
  .bar > span {
    flex-basis: 0;
  }
  .bar.whole {
    width: 22px;
    opacity: 0.55;
  }
  /* A calendar's color, light or dark enough to be seen on this theme. */
  .tint {
    background: light-dark(
      oklch(from var(--c) min(l, 0.64) c h),
      oklch(from var(--c) max(l, 0.66) c h)
    );
  }
  .due {
    flex-shrink: 0;
    width: 6px;
    height: 6px;
    box-sizing: border-box;
    border: 1.5px solid var(--red-text);
    border-radius: 1.5px;
  }
  .landed .due {
    animation: land 520ms cubic-bezier(0.3, 1.7, 0.5, 1);
  }
  @keyframes land {
    from {
      transform: scale(3.4);
    }
  }

  .months {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 6px;
    padding-top: 4px;
  }
  .month {
    height: 52px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 7px;
    border-radius: 12px;
    font-size: 14px;
    transition: background 140ms ease;
  }
  .month:focus-visible {
    outline-offset: -2px;
  }
  .month:hover {
    background: var(--raised);
  }
  .month.current {
    color: var(--blue-text);
    font-weight: 700;
  }
  .month.picked {
    background: var(--text);
    color: var(--sidebar);
    font-weight: 700;
  }
  .month-bar {
    height: 4px;
    border-radius: 2px;
    background: var(--off);
    transition: width var(--spring);
  }

  .fold {
    display: flex;
    align-items: center;
    gap: 8px;
    width: 100%;
    height: 32px;
    box-sizing: border-box;
    margin: 4px 0 8px;
    padding: 0 10px 0 6px;
    border-radius: 10px;
    font-size: 13px;
    color: var(--muted);
    white-space: nowrap;
  }
  .fold:hover {
    background: var(--raised);
  }
  .fold b {
    font-weight: 600;
    color: var(--text-soft);
  }
  .sum {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    text-align: left;
  }
  .fold svg {
    width: 14px;
    height: 8px;
    stroke-width: 1.8;
    transition: transform var(--soft);
  }
  .fold[aria-expanded="false"] svg {
    transform: rotate(180deg);
  }

  .card {
    position: fixed;
    z-index: 35;
    box-sizing: border-box;
    padding: 12px 14px;
    border: 1px solid var(--edge);
    border-radius: 14px;
    background: var(--menu);
    box-shadow: 0 16px 40px rgb(0 0 0 / 0.28);
    font-size: 13px;
    pointer-events: none;
    animation: card 180ms cubic-bezier(0.2, 0.8, 0.2, 1);
    transition: top var(--soft);
  }
  @keyframes card {
    from {
      opacity: 0;
      transform: translateX(-8px);
    }
  }
  .card p {
    margin: 0;
  }
  .when {
    display: flex;
    align-items: baseline;
    gap: 8px;
    padding-bottom: 5px;
    color: var(--muted);
  }
  .when strong {
    font-size: 14.5px;
    color: var(--text);
  }
  .line {
    display: flex;
    align-items: center;
    gap: 8px;
    line-height: 23px;
    white-space: nowrap;
  }
  .from {
    flex: 0 0 60px;
    color: var(--muted);
    font-variant-numeric: tabular-nums;
  }
  .from.late {
    color: var(--red-text);
  }
  .dot {
    flex-shrink: 0;
    width: 9px;
    height: 9px;
    border-radius: 50%;
  }
  .card .due {
    width: 9px;
    height: 9px;
    border-radius: 2.5px;
  }
  .what {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .done .what {
    color: var(--muted);
    text-decoration: line-through;
  }
  .none {
    color: var(--muted);
  }
  @media (prefers-reduced-motion: reduce) {
    .mini,
    .mini :global(*),
    .card {
      transition: none !important;
      animation: none !important;
    }
  }
</style>
