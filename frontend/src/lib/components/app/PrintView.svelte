<script lang="ts">
import { isSameMonth } from "date-fns";
import { type ViewMode, weekNumber } from "../../calendarView";
import { chunk, type DayTask, eventTimeLabel, monthGrid, timeText, weekdayLabels } from "../../dates";
import type { Colored } from "../../eventColors";
import { format, t } from "../../i18n";
import { prefs } from "../../prefs.svelte";
import type { CalendarEvent } from "../../types";

/** What goes on paper: a month as a table, anything else as a list by day. On screen it is never seen. */
interface Props {
  title: string;
  mode: ViewMode;
  cursor: Date;
  days: Date[];
  itemsFor: (day: Date) => { events: CalendarEvent[]; tasks: DayTask[] };
  eventColor: (event: Colored) => string;
  calendarName: (calendarId: string) => string;
}

let { title, mode, cursor, days, itemsFor, eventColor, calendarName }: Props = $props();

const weeks = $derived(
  mode === "month" ? chunk(monthGrid(cursor), 7).filter((w) => w.some((d) => isSameMonth(d, cursor))) : [],
);
const list = $derived(
  mode === "month"
    ? []
    : days
        .map((day) => ({ day, ...itemsFor(day) }))
        .filter(({ events, tasks }) => days.length <= 7 || events.length || tasks.length),
);
const start = (event: CalendarEvent) => (event.allDay ? "" : timeText(event.start));
</script>

<div class="paper" class:month={mode === "month"}>
  <h1>{title}</h1>
  {#if mode === "month"}
    <table>
      <thead>
        <tr>
          {#if prefs.weekNumbers}<th class="number"></th>{/if}
          {#each weekdayLabels("EEE") as name (name)}<th>{name}</th>{/each}
        </tr>
      </thead>
      <tbody>
        {#each weeks as week (week[0].getTime())}
          <tr>
            {#if prefs.weekNumbers}<td class="number">{weekNumber(week[0])}</td>{/if}
            {#each week as day (day.getTime())}
              {@const { events, tasks } = itemsFor(day)}
              <td class:other={!isSameMonth(day, cursor)}>
                <span class="day">{format(day, "d")}</span>
                {#each events as event (event.id)}
                  <p style:--c={eventColor(event)}><b>{start(event)}</b> {event.title}</p>
                {/each}
                {#each tasks as { task } (task.id)}
                  <p class="task" class:done={task.completed}>{task.content}</p>
                {/each}
              </td>
            {/each}
          </tr>
        {/each}
      </tbody>
    </table>
  {:else}
    {#each list as { day, events, tasks } (day.getTime())}
      <section>
        <h2>{format(day, "EEEE, MMMM d")}</h2>
        {#each events as event (event.id)}
          <div class="line" style:--c={eventColor(event)}>
            <span class="time">{eventTimeLabel(event, day)}</span>
            <span><b>{event.title}</b>{event.location ? ` · ${event.location}` : ""}</span>
            <span class="calendar">{calendarName(event.calendarId)}</span>
          </div>
        {/each}
        {#each tasks as { task } (task.id)}
          <div class="line">
            <span class="time">{task.dueTime ? timeText(task.dueTime) : ""}</span>
            <span class="task" class:done={task.completed}>{task.content}</span>
          </div>
        {/each}
        {#if !events.length && !tasks.length}<p class="none">{t("Nothing planned")}</p>{/if}
      </section>
    {:else}
      <p class="none">{t("Nothing planned")}</p>
    {/each}
  {/if}
</div>

<style>
  .paper {
    display: none;
  }
  @media print {
    @page {
      margin: 12mm;
    }
    @page month {
      margin: 10mm;
      size: landscape;
    }
    .month {
      page: month;
    }
    :global(html),
    :global(body.windar-app) {
      height: auto;
      overflow: visible;
      background: white !important;
      color-scheme: light;
    }
    :global(body.windar-app *:not(:has(.paper), .paper, .paper *)) {
      display: none;
    }
    .paper {
      display: block;
      color: black;
      font-size: 10pt;
      print-color-adjust: exact;
    }
  }
  h1 {
    margin: 0 0 4mm;
    font-size: 17pt;
  }
  h2 {
    margin: 5mm 0 1.5mm;
    padding-bottom: 1mm;
    border-bottom: 1px solid #bbb;
    font-size: 11.5pt;
    break-after: avoid;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    table-layout: fixed;
  }
  tr {
    break-inside: avoid;
  }
  th {
    padding-bottom: 1mm;
    font-size: 9pt;
    text-align: left;
  }
  td {
    height: 20mm;
    padding: 1mm;
    border: 1px solid #bbb;
    font-size: 8pt;
    vertical-align: top;
    overflow-wrap: anywhere;
  }
  .number {
    width: 7mm;
    border: 0;
    color: #666;
    font-size: 8pt;
  }
  .day {
    font-weight: 700;
  }
  .other {
    color: #888;
  }
  p {
    margin: 0.6mm 0 0;
  }
  td p:not(.task) {
    padding-left: 1.2mm;
    border-left: 2px solid var(--c);
  }
  .line {
    display: grid;
    grid-template-columns: 38mm 1fr auto;
    gap: 3mm;
    padding: 0.8mm 0;
    break-inside: avoid;
  }
  .line .time {
    padding-left: 2mm;
    border-left: 3px solid var(--c, transparent);
  }
  .calendar,
  .none {
    color: #666;
    font-size: 8.5pt;
  }
  .task::before {
    content: "☐ ";
  }
  .task.done::before {
    content: "☑ ";
  }
  .done {
    color: #666;
    text-decoration: line-through;
  }
</style>
