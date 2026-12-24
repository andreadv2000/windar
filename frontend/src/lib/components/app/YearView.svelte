<script lang="ts">
import { addMonths, addYears, isSameDay, isSameMonth, startOfYear } from "date-fns";
import { chunk, dayKey, monthGrid, weekdayLabels } from "../../dates";
import { count, format, t } from "../../i18n";
import { hoursText } from "../../miniMonth";
import type { Calendar, CalendarEvent, Task } from "../../types";
import { yearLoad, yearShade } from "../../viewLayout";

/** Year view: twelve small months, each day shaded by its hours, of all calendars or of one. */
interface Props {
  year: Date;
  today: Date;
  events: CalendarEvent[];
  tasks: Task[];
  calendars: Calendar[];
  onmonth: (month: Date) => void;
  onday: (day: Date) => void;
}

let { year, today, events, tasks, calendars, onmonth, onday }: Props = $props();

let picked = $state<string | null>(null);
/** Null again once its calendar is hidden. */
const only = $derived(calendars.find((c) => c.id === picked) ?? null);
const start = $derived(startOfYear(year));
const months = $derived(Array.from({ length: 12 }, (_, i) => addMonths(start, i)));
const load = $derived(yearLoad(events, tasks, { start, end: addYears(start, 1) }, only?.id ?? null));
const monthHours = $derived.by(() => {
  const sums = new Array<number>(12).fill(0);
  for (const [key, { hours }] of load) sums[Number(key.slice(5, 7)) - 1] += hours;
  return sums;
});
let pointed = $state<Date | null>(null);

function label(day: Date): string {
  const held = load.get(dayKey(day));
  const what = held
    ? [held.hours ? hoursText(held.hours) : "", count(held.items, "item")].filter(Boolean).join(" · ")
    : t("nothing planned");
  return `${format(day, "EEEE, MMMM d")}: ${what}`;
}
</script>

<div class="year">
  <div class="top">
    <div class="filters" role="group" aria-label={t("Calendars")}>
      <button class="filter" aria-pressed={only === null} onclick={() => (picked = null)}>{t("All calendars")}</button>
      {#each calendars as calendar (calendar.id)}
        <button class="filter" aria-pressed={only?.id === calendar.id} onclick={() => (picked = calendar.id)}>
          <span class="dot" style:background={calendar.color}></span>{calendar.name}
        </button>
      {/each}
    </div>
    <span class="tip" aria-hidden="true">{pointed ? label(pointed) : t("Point at a day to see what it holds")}</span>
  </div>
  <div class="months" style:--hue={only?.color ?? "var(--blue)"} role="presentation" onpointerleave={() => (pointed = null)}>
    {#each months as month, i (month.getTime())}
      <section class="month" class:current={isSameMonth(month, today)} aria-label={format(month, "MMMM yyyy")}>
        <div class="title">
          <button class="name" onclick={() => onmonth(month)}>{format(month, "MMMM")}</button>
          <span>{monthHours[i] ? hoursText(Math.max(1, Math.round(monthHours[i]))) : ""}</span>
        </div>
        <div class="days">
          {#each weekdayLabels() as wd, n (n)}<span class="wd">{wd}</span>{/each}
          {#each chunk(monthGrid(month), 7) as week (week[0].getTime())}
            {#if week.some((day) => isSameMonth(day, month))}
              {#each week as day (day.getTime())}
                {#if isSameMonth(day, month)}
                  <button
                    class="day"
                    class:is-today={isSameDay(day, today)}
                    style:--shade="{yearShade(load.get(dayKey(day)))}%"
                    aria-label={label(day)}
                    onpointerenter={() => (pointed = day)}
                    onfocus={() => (pointed = day)}
                    onclick={() => onday(day)}>{format(day, "d")}</button
                  >
                {:else}
                  <span></span>
                {/if}
              {/each}
            {/if}
          {/each}
        </div>
      </section>
    {/each}
  </div>
</div>

<style>
  .year {
    display: flex;
    flex-direction: column;
    height: 100%;
  }
  .top {
    display: flex;
    align-items: center;
    gap: 18px;
    flex-shrink: 0;
    padding: 11px 24px 5px 18px;
  }
  .filters {
    display: flex;
    gap: 4px;
    min-width: 0;
    overflow-x: auto;
    scrollbar-width: none;
  }
  .filter {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-shrink: 0;
    height: 32px;
    padding: 0 13px;
    border-radius: 999px;
    font-size: 13px;
    color: var(--text-soft);
    white-space: nowrap;
    transition: background 200ms ease;
  }
  .filter:hover {
    background: var(--raised);
  }
  .filter[aria-pressed="true"] {
    background: var(--raised-2);
    color: var(--text);
  }
  .dot {
    width: 9px;
    height: 9px;
    border-radius: 3px;
  }
  .tip {
    flex-shrink: 0;
    margin-left: auto;
    font-size: 13px;
    color: var(--text-soft);
    white-space: nowrap;
  }
  .months {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    padding: 4px 12px 14px;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(205px, 1fr));
    gap: 4px 6px;
    align-content: start;
  }
  .month {
    padding: 10px 13px 13px;
    border: 1px solid transparent;
    border-radius: 14px;
    transition: background 180ms ease;
  }
  .month:hover {
    background: var(--panel);
  }
  .month.current {
    border-color: var(--edge);
    background: var(--panel);
  }
  .title {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    margin-bottom: 6px;
    font-size: 13px;
    color: var(--muted);
  }
  .name {
    padding: 0;
    border: 0;
    background: none;
    font-size: 16px;
    font-weight: 700;
    color: var(--text);
  }
  .name:hover,
  .current .name {
    color: var(--red-text);
  }
  .days {
    display: grid;
    grid-template-columns: repeat(7, 1fr);
    gap: 3px;
  }
  .wd {
    text-align: center;
    font-size: 11px;
    color: var(--muted);
  }
  .day {
    height: 22px;
    padding: 0;
    border: 0;
    border-radius: 6px;
    background: color-mix(in srgb, var(--hue) var(--shade), var(--raised));
    font-size: 11.5px;
    text-align: center;
    color: var(--text);
    transition:
      background 360ms ease,
      scale 160ms ease;
  }
  .day:hover {
    scale: 1.2;
    outline: 1.5px solid var(--text);
  }
  .day.is-today {
    outline: 2px solid var(--accent);
    outline-offset: 1px;
    font-weight: 700;
  }
  /* No room for both. */
  @container (max-width: 820px) {
    .tip {
      display: none;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .day,
    .month,
    .filter {
      transition: none;
    }
  }
</style>
