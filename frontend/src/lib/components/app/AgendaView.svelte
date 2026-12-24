<script lang="ts">
import { isSameDay } from "date-fns";
import { tick } from "svelte";
import { type AgendaRow, agendaHeading, agendaRows, type GridItem } from "../../calendarView";
import { type DayTask, dayKey, eventTimeLabel, priorityMark, taskLabel } from "../../dates";
import type { Colored } from "../../eventColors";
import { format, t } from "../../i18n";
import type { CalendarEvent, Task } from "../../types";

/** Agenda view: what a month holds, one day after the other. Days with nothing are left out, except today. */
interface Props {
  /** The month, as read aloud. */
  label: string;
  days: Date[];
  /** The day to start from. */
  cursor: Date;
  today: Date;
  now: Date;
  itemsFor: (day: Date) => { events: CalendarEvent[]; tasks: DayTask[] };
  eventColor: (event: Colored) => string;
  calendarName: (calendarId: string) => string;
  projectName: (projectId: string) => string;
  onevent: (event: CalendarEvent, anchor: HTMLElement) => void;
  ontask: (task: Task, anchor: HTMLElement) => void;
  ontoggle: (taskId: string) => void;
  onitemmenu: (e: MouseEvent, item: GridItem) => void;
  onfocusitem: (item: GridItem | null) => void;
  onday: (day: Date) => void;
  onnew: (day: Date) => void;
}

let {
  label,
  days,
  cursor,
  today,
  now,
  itemsFor,
  eventColor,
  calendarName,
  projectName,
  onevent,
  ontask,
  ontoggle,
  onitemmenu,
  onfocusitem,
  onday,
  onnew,
}: Props = $props();

const listed = $derived(
  days
    .map((day) => {
      const isToday = isSameDay(day, today);
      return { day, isToday, rows: agendaRows(itemsFor(day), day, isToday ? now : today) };
    })
    .filter((d) => d.rows.length || d.isToday),
);
const isEmpty = $derived(listed.every((d) => d.rows.length === 0));

let scroller: HTMLElement;
/** The first listed day from the cursor on. */
const target = $derived(listed.find((d) => d.day >= cursor)?.day ?? listed.at(-1)?.day);
const targetKey = $derived(target ? dayKey(target) : "");
$effect(() => {
  const key = targetKey;
  void cursor;
  tick().then(() => {
    const section = scroller?.querySelector<HTMLElement>(`[data-day="${key}"]`);
    if (section) scroller.scrollTop = section.offsetTop;
  });
});

function place({ item, left }: AgendaRow): string {
  if (left) return t`Now, ${left} left`;
  if (item.kind === "task") return (item.task.projectId && projectName(item.task.projectId)) || "Todoist";
  return [item.event.location, calendarName(item.event.calendarId)].filter(Boolean).join(" · ");
}
</script>

<div class="agenda" role="region" aria-label={label} bind:this={scroller}>
  {#each listed as { day, isToday, rows } (dayKey(day))}
    {@const heading = agendaHeading(day, today)}
    <section class:today={isToday} class:past={day < today} data-day={dayKey(day)}>
      <h2>
        <button class="date" title={t("Open day")} aria-label="{heading.label} {heading.sub}" onclick={() => onday(day)}>
          <span class="num">{format(day, "d")}</span>
          <span class="names"><span class="wd">{format(day, "EEEE")}</span><span class="when">{isToday ? t("Today") : format(day, "MMMM")}</span></span>
        </button>
      </h2>
      <ul>
        {#each rows as row (row.item.kind + (row.item.kind === "event" ? row.item.event.id : row.item.task.id))}
          {@const item = row.item}
          <li oncontextmenu={(e) => onitemmenu(e, item)}>
            {#if item.kind === "event"}
              <button
                class="row"
                class:over={row.past}
                class:now={row.left}
                style:--c={eventColor(item.event)}
                aria-label={[item.event.title, eventTimeLabel(item.event, day), place(row)].filter(Boolean).join(", ")}
                onfocus={() => onfocusitem(item)}
                onclick={(e) => onevent(item.event, e.currentTarget)}
              >
                <span class="times"><span class="from">{row.from}</span><span class="to">{row.to}</span></span>
                <span class="stripe"></span>
                <span class="text"><span class="title">{item.event.title}</span><span class="about">{place(row)}</span></span>
              </button>
            {:else}
              {@const mark = priorityMark(item.task.priority)}
              <div class="row" class:over={item.task.completed}>
                <span class="times" class:late={row.overdue}><span class="from">{row.from}</span><span class="to">{row.to}</span></span>
                <button
                  class="check"
                  role="checkbox"
                  aria-checked={item.task.completed}
                  aria-label={t`Complete ${item.task.content}`}
                  onclick={() => ontoggle(item.task.id)}
                >
                  {#if item.task.completed}<svg viewBox="0 0 12 12" aria-hidden="true"><path d="m2.5 6.5 2.5 2.5 4.5-5" /></svg>{/if}
                </button>
                <button
                  class="text"
                  aria-label={taskLabel(item.task)}
                  onfocus={() => onfocusitem(item)}
                  onclick={(e) => ontask(item.task, e.currentTarget)}
                >
                  <span class="title">{#if mark}<b class="mark" style:color={mark.color}>{mark.marks}</b>{/if}{item.task.content}</span>
                  <span class="about">{place(row)}</span>
                </button>
              </div>
            {/if}
          </li>
        {:else}
          <li><button class="free" onclick={() => onnew(day)}>{t("Nothing planned")}</button></li>
        {/each}
      </ul>
    </section>
  {/each}
  {#if isEmpty && !listed.length}<p class="none">{t("Nothing planned this month")}</p>{/if}
  <div class="end"></div>
</div>

<style>
  .agenda {
    position: relative; /* the days' offsetTop is measured from here */
    height: 100%;
    overflow-y: auto;
    padding: 0 24px;
    box-sizing: border-box;
  }
  section {
    display: grid;
    grid-template-columns: 172px minmax(0, 1fr);
    gap: 18px;
    padding: 14px 0;
    border-bottom: 1px solid var(--line);
  }
  h2 {
    margin: 0;
  }
  .date {
    position: sticky;
    top: 14px;
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 4px 10px 4px 4px;
    border-radius: 12px;
    text-align: left;
  }
  .date:hover {
    background: var(--raised);
  }
  .num {
    display: grid;
    place-items: center;
    width: 44px;
    height: 44px;
    border-radius: 50%;
    font-family: var(--font-display);
    font-size: 25px;
    font-weight: 600;
  }
  .today .num {
    background: var(--blue);
    color: var(--on-accent);
    font-size: 21px;
  }
  .names,
  .text,
  .times {
    display: flex;
    flex-direction: column;
    min-width: 0;
  }
  .wd {
    font-size: 15px;
    font-weight: 600;
  }
  .when,
  .about,
  .to {
    font-size: 13px;
    color: var(--muted);
  }
  .today .when {
    color: var(--blue-text);
  }
  .past .num,
  .past .wd {
    color: var(--text-dim);
  }
  ul {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .row {
    display: flex;
    align-items: stretch;
    gap: 14px;
    width: 100%;
    box-sizing: border-box;
    padding: 8px 12px;
    border-radius: 12px;
    text-align: left;
  }
  .row:hover,
  .free:hover {
    background: var(--raised);
  }
  .row.now {
    background: color-mix(in srgb, var(--c) 18%, var(--main));
  }
  .times {
    flex: 0 0 74px;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .from {
    font-size: 14px;
    line-height: 21px;
    color: var(--text-soft);
  }
  .late .from {
    color: var(--red-text);
  }
  .stripe {
    flex: 0 0 4px;
    margin: 2px 7px;
    border-radius: 2px;
    background: var(--c);
  }
  .text {
    flex: 1;
    text-align: left;
  }
  .title {
    font-size: 15px;
    font-weight: 600;
    line-height: 21px;
    overflow-wrap: anywhere;
  }
  .about {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .over .title,
  .over .from {
    color: var(--muted);
  }
  .mark {
    margin-right: 5px;
  }
  .check {
    flex: none;
    align-self: flex-start;
    display: grid;
    place-items: center;
    width: 18px;
    height: 18px;
    margin-top: 2px;
    border: 1.5px solid #e5483c;
    border-radius: 5px;
    color: white;
  }
  .over .check {
    background: #e5483c;
  }
  .check svg {
    width: 12px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .free {
    padding: 14px 12px;
    border-radius: 12px;
    color: var(--muted);
  }
  .none {
    padding: 60px 0;
    text-align: center;
    color: var(--muted);
  }
  .end {
    height: 50%;
  }
  @container (max-width: 620px) {
    section {
      grid-template-columns: minmax(0, 1fr);
      gap: 6px;
    }
    .date {
      position: static;
    }
  }
</style>
