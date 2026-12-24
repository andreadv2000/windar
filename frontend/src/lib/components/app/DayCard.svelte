<script lang="ts">
import { agendaHeading, agendaRows, type GridItem } from "../../calendarView";
import { eventsOnDay, tasksOnDay } from "../../dates";
import type { Colored } from "../../eventColors";
import { t } from "../../i18n";
import type { CalendarEvent, Task } from "../../types";

/** Everything on one day of the Month view, in a card next to it. */
interface Props {
  day: Date;
  today: Date;
  now: Date;
  events: CalendarEvent[];
  tasks: Task[];
  eventColor: (event: Colored) => string;
  onitem: (item: GridItem) => void;
  ontoggle: (taskId: string) => void;
  onopenday: () => void;
}

let { day, today, now, events, tasks, eventColor, onitem, ontoggle, onopenday }: Props = $props();

const heading = $derived(agendaHeading(day, today));
const rows = $derived(
  agendaRows({ events: eventsOnDay(events, day), tasks: tasksOnDay(tasks, day, today) }, day, now),
);
</script>

<div class="card">
  <div class="head"><h3>{heading.label}</h3><span>{heading.sub}</span></div>
  <div class="rows">
    {#each rows as { item, from, to, left, past, overdue } (item.kind === "event" ? `e${item.event.id}` : `t${item.task.id}`)}
      <div class="row" class:past class:done={item.kind === "task" && item.task.completed} class:high={item.kind === "task" && item.task.priority === 4}>
        {#if item.kind === "event"}
          <span class="tint" style:background={eventColor(item.event)}></span>
        {:else}
          <button
            class="tickbox"
            role="checkbox"
            aria-checked={item.task.completed}
            aria-label={t`Complete ${item.task.content}`}
            onclick={() => ontoggle(item.task.id)}
          ></button>
        {/if}
        <button class="what" onclick={() => onitem(item)}>
          <span class="name">{item.kind === "event" ? item.event.title : item.task.content}</span>
          <span class="when" class:overdue>{left ? t`Now, ${left} left` : to ? `${from} – ${to}` : from}</span>
        </button>
      </div>
    {:else}
      <p>{t("Nothing planned")}</p>
    {/each}
  </div>
  <button class="open" onclick={onopenday}>{t("Open day")}</button>
</div>

<style>
  .card {
    padding: 16px;
  }
  .head {
    display: flex;
    align-items: baseline;
    gap: 9px;
    margin: 0 4px 6px;
    font-size: 13px;
    color: var(--muted);
  }
  h3 {
    margin: 0;
    font-size: 17px;
    color: var(--text);
  }
  .rows {
    max-height: min(420px, calc(100vh - 160px));
    overflow: hidden auto;
  }
  .row {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 0 4px;
    border-radius: 10px;
  }
  .row:hover {
    background: var(--raised);
  }
  .past {
    opacity: 0.6;
  }
  .tint {
    flex-shrink: 0;
    width: 4px;
    height: 30px;
    margin: 0 5px;
    border-radius: 2px;
  }
  .what {
    display: grid;
    flex: 1;
    min-width: 0;
    padding: 5px 0;
    text-align: left;
  }
  .name {
    font-size: 14px;
    font-weight: 600;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .done .name {
    color: var(--muted);
  }
  .when {
    font-size: 13px;
    color: var(--text-dim);
  }
  .overdue {
    color: var(--red-text);
  }
  p {
    margin: 6px 4px;
    font-size: 14px;
    color: var(--text-dim);
  }
  .open {
    width: 100%;
    height: 38px;
    margin-top: 10px;
    border-radius: 999px;
    background: var(--raised);
    font-size: 14px;
    font-weight: 600;
    text-align: center;
  }
  .open:hover {
    background: var(--raised-2);
  }
</style>
