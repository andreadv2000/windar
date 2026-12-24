<script lang="ts">
import { addDays, addMinutes, differenceInCalendarDays, isSameDay, isSameMonth } from "date-fns";
import {
  agendaRows,
  hasColumns,
  hourLabel,
  isExtra,
  MAIN_MODES,
  VIEW_LABELS,
  viewHeading,
  viewRange,
} from "../../calendarView";
import { eventsOnDay, monthGrid, timeText } from "../../dates";
import { count, format, t } from "../../i18n";
import { prefs } from "../../prefs.svelte";
import type { CalendarEvent } from "../../types";

/** What the settings do, drawn small: the main window when it opens, and the widget and a reminder on the
 * desktop. Only to look at: it repeats what the settings themselves say. */
interface Props {
  today: Date;
  events: CalendarEvent[];
}

let { today, events }: Props = $props();

const FIRST_HOUR = 7;
const HOUR_PX = 18;
const HEAD_PX = 32;
const MONTHS = $derived(Array.from({ length: 12 }, (_, i) => format(new Date(2000, i, 1), "MMM")));

/** The days with a column; those of a week while the view has none. */
const range = $derived(viewRange(hasColumns(prefs.openingView) ? prefs.openingView : "week", today));
const agenda = $derived(
  Array.from({ length: 5 }, (_, i) => addDays(today, i)).map((day) => ({
    day,
    rows: agendaRows({ events: eventsOnDay(events, day), tasks: [] }, day, today).slice(0, 2),
  })),
);
/** Enough days for any first day of the week, so that the columns slide instead of being drawn anew. */
const columns = $derived(
  Array.from({ length: 13 }, (_, i) => {
    const day = addDays(today, i - 6);

    const isToday = i === 6;
    // The columns of the days left out have no width.
    const place = differenceInCalendarDays(day, range.start);
    const length = differenceInCalendarDays(range.end, range.start);
    const inside = place >= 0 && place < length;
    return {
      day,
      isToday,
      left: inside ? (place * 100) / length : place < 0 ? 0 : 100,
      width: inside ? 100 / length : 0,
      blocks: eventsOnDay(events, day)
        .filter((e) => !e.allDay && isSameDay(e.start, day))
        .map((e) => {
          const start = e.start.getHours() * 60 + e.start.getMinutes();
          const length = (e.end.getTime() - e.start.getTime()) / 60_000;
          return {
            id: e.id,
            top: HEAD_PX + ((start - FIRST_HOUR * 60) * HOUR_PX) / 60,
            height: Math.max(8, (length * HOUR_PX) / 60 - 2),
          };
        })
        .filter((b) => b.top >= HEAD_PX),
    };
  }),
);

/** The example on the desktop: the next event, or a made-up one. */
const sample = $derived.by(() => {
  const now = new Date();
  const next = events
    .filter((e) => !e.allDay && e.start > now)
    .sort((a, b) => a.start.getTime() - b.start.getTime())[0];
  if (next) return { title: next.title, start: next.start, end: next.end };
  const start = addMinutes(addDays(today, 1), 10 * 60);
  return { title: t("Your next event"), start, end: addMinutes(start, 60) };
});

const lead = $derived.by(() => {
  const n = prefs.defaultAlertMinutes;
  if (n === 0) return t("Starting now");
  return t`In ${n % 60 === 0 ? count(n / 60, "hour") : count(n, "minute")}`;
});
const heading = $derived(viewHeading(prefs.openingView, today, today));
const showsColumns = $derived(hasColumns(prefs.openingView));
/** As in the top bar: the last button has the name of another view when that is the one. */
const views = $derived([...MAIN_MODES, isExtra(prefs.openingView) ? prefs.openingView : null]);
</script>

<div class="previews" aria-hidden="true">
  <h3>{t("When Windar opens")}</h3>
  <div class="screen window {prefs.topBar}">
    <div class="bar">
      <span class="when">{prefs.topBar === "narrow" ? heading.compact : heading.main}</span>
      <span class="views">
        {#each views as m, i (i)}
          {@const name = m ? t(VIEW_LABELS[m]) : "…"}
          <span class:on={m === prefs.openingView}>{prefs.topBar === "narrow" ? name[0] : name}</span>
        {/each}
      </span>
      <svg viewBox="0 0 20 20"><circle cx="8.5" cy="8.5" r="5.5" /><path d="m13 13 4.5 4.5" /></svg>
    </div>
    <div class="layer" class:shown={showsColumns}>
      {#each [8, 11, 14, 17, 20] as hour (hour)}
        <span class="hour" style:top="{HEAD_PX + (hour - FIRST_HOUR) * HOUR_PX - 8}px">{hourLabel(hour)}</span>
      {/each}
      <div class="days">
        {#each columns as c (c.day.getTime())}
          <div class="day" class:today={c.isToday} style:left="{c.left}%" style:width="{c.width}%" style:opacity={c.width ? 1 : 0}>
            <span class="date">{format(c.day, prefs.openingView === "day" ? "EEEE d" : "EEEEE d")}</span>
            {#each c.blocks as b (b.id)}<span class="block" style:top="{b.top}px" style:height="{b.height}px"></span>{/each}
          </div>
        {/each}
      </div>
    </div>
    <div class="layer month" class:shown={prefs.openingView === "month"}>
      {#each monthGrid(today) as day (day.getTime())}
        <span class:other={!isSameMonth(day, today)} class:today={isSameDay(day, today)}>{format(day, "d")}</span>
      {/each}
    </div>
    <div class="layer agenda" class:shown={prefs.openingView === "agenda"}>
      {#each agenda as { day, rows } (day.getTime())}
        <div><b>{format(day, "EEE d")}</b><span>{rows.map((r) => (r.item.kind === "event" ? r.item.event.title : "")).join(" · ") || t("Nothing planned")}</span></div>
      {/each}
    </div>
    <div class="layer year" class:shown={prefs.openingView === "year"}>
      {#each MONTHS as name, i (name)}<span class:today={i === today.getMonth()}>{name}</span>{/each}
    </div>
  </div>

  <h3>{t("On your desktop")}</h3>
  <div class="screen desktop">
    <div class="tuck" class:hides={prefs.edgeHide} style:width="{74 * prefs.zoom}px">
      <div class="widget" style:transform="scale({prefs.zoom})">
        <div class="card"><b>{format(today, "EEE").toUpperCase()}</b> {format(today, "d")}<br /><i>{format(today, "MMMM")}</i></div>
        <div class="card tall"><i>{timeText(sample.start)}</i><span class="title">{sample.title}</span></div>
      </div>
    </div>
    {#key prefs.defaultAlertMinutes}
      <div class="toast">
        <strong>{sample.title}</strong>
        <span>{lead}</span>
        <span>{timeText(sample.start)} – {timeText(sample.end)}</span>
      </div>
    {/key}
    <div class="taskbar"></div>
  </div>
</div>

<style>
  h3 {
    margin: 0 0 10px;
    font-size: 15px;
    font-weight: 700;
  }
  .screen {
    position: relative;
    height: 300px;
    border: 1px solid var(--edge);
    border-radius: 16px;
    background: var(--main);
    overflow: hidden;
  }
  .screen + h3 {
    margin-top: 16px;
  }
  .layer {
    position: absolute;
    inset: 0;
    opacity: 0;
    transition: opacity 260ms ease;
  }
  .window {
    --bar: 38px;
    height: calc(300px + var(--bar));
  }
  .window .layer {
    top: var(--bar);
  }
  .window .month,
  .window .year {
    top: calc(var(--bar) + 12px);
  }
  .bar {
    display: flex;
    align-items: center;
    gap: 8px;
    height: var(--bar);
    box-sizing: border-box;
    padding: 0 10px;
    border-bottom: 1px solid var(--line);
    font-size: 10px;
    white-space: nowrap;
  }
  .when {
    flex: 1 1 0;
    font-weight: 700;
  }
  .views {
    display: flex;
    padding: 2px;
    border-radius: 999px;
    background: var(--raised);
    color: var(--text-dim);
  }
  .views span {
    min-width: 38px;
    padding: 2px 4px;
    border-radius: 999px;
    text-align: center;
    transition: width 380ms cubic-bezier(0.2, 0.8, 0.2, 1);
  }
  .standard .views span {
    width: 32px;
  }
  .narrow .views span {
    width: 18px;
  }
  .views .on {
    background: var(--accent);
    color: var(--on-accent);
  }
  .bar svg {
    flex: 0 0 auto;
    width: 11px;
    height: 11px;
    margin-left: auto;
    fill: none;
    stroke: var(--text-soft);
    stroke-width: 2;
    stroke-linecap: round;
  }
  .full .bar::after {
    content: "";
    order: 1;
    flex: 1 1 0;
  }
  .full .bar svg {
    order: 2;
  }
  .full .bar::after {
    margin-right: -19px;
  }
  .layer.shown {
    opacity: 1;
  }
  .hour {
    position: absolute;
    left: 0;
    width: 40px;
    text-align: right;
    white-space: nowrap;
    font-size: 11px;
    color: var(--muted);
  }
  .days {
    position: absolute;
    inset: 0 0 0 48px;
    overflow: hidden;
  }
  .day {
    position: absolute;
    top: 0;
    bottom: 0;
    box-sizing: border-box;
    border-left: 1px solid var(--line);
    overflow: hidden;
    transition:
      left 480ms cubic-bezier(0.2, 0.9, 0.2, 1),
      width 480ms cubic-bezier(0.2, 0.9, 0.2, 1),
      opacity 260ms ease;
  }
  .day.today {
    background: var(--today-col);
  }
  .date {
    display: block;
    padding-top: 8px;
    text-align: center;
    white-space: nowrap;
    font-size: 12px;
    color: var(--text-soft);
  }
  .block {
    position: absolute;
    left: 3px;
    right: 3px;
    border-radius: 5px;
    background: var(--day-mark);
  }
  .month,
  .year {
    inset: 12px;
    display: grid;
    grid-template-columns: repeat(7, minmax(0, 1fr));
    gap: 4px;
    font-size: 11px;
  }
  .year {
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 8px;
    font-size: 12px;
  }
  .month span,
  .year span {
    padding: 4px 6px;
    border-radius: 6px;
    background: var(--tile);
  }
  .agenda {
    inset: 14px;
    display: flex;
    flex-direction: column;
    gap: 12px;
    font-size: 12px;
  }
  .agenda div {
    display: grid;
    grid-template-columns: 54px minmax(0, 1fr);
  }
  .agenda span {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    color: var(--text-soft);
  }
  .month .other {
    color: var(--faint);
  }
  .month .today,
  .year .today {
    background: var(--accent);
    color: var(--on-accent);
  }

  .desktop {
    background: light-dark(#b9cbe6, #27324a);
  }
  .taskbar {
    position: absolute;
    inset: auto 0 0;
    height: 26px;
    background: light-dark(#eef2f9, #161b28);
  }
  .tuck {
    position: absolute;
    top: 12px;
    right: 10px;
    height: 0;
    transition: width 380ms cubic-bezier(0.3, 1.25, 0.5, 1);
  }
  .tuck.hides {
    animation: tuck 6s ease-in-out infinite;
  }
  .widget {
    width: 74px;
    transform-origin: 0 0;
    transition: transform 380ms cubic-bezier(0.3, 1.25, 0.5, 1);
    font-size: 11px;
    line-height: 1.4;
  }
  .card {
    height: 46px;
    box-sizing: border-box;
    padding: 8px;
    border-radius: 10px;
    background: var(--color-agenda);
    font-weight: 700;
    overflow: hidden;
  }
  .card.tall {
    height: 100px;
    margin-top: 5px;
  }
  .card b {
    color: var(--soft-text);
  }
  .card i {
    font-style: normal;
    font-weight: 400;
    color: var(--text-dim);
  }
  .title {
    display: -webkit-box;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 4;
    line-clamp: 4;
    overflow: hidden;
    overflow-wrap: anywhere;
    font-weight: 400;
  }
  .toast {
    position: absolute;
    left: 10px;
    bottom: 36px;
    width: 130px;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    padding: 10px 9px;
    border-radius: 10px;
    background: var(--menu);
    font-size: 11px;
    color: var(--text-soft);
    animation: toast 480ms cubic-bezier(0.2, 0.9, 0.2, 1) backwards;
  }
  .toast strong {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-size: 12px;
    color: var(--text);
  }
  @keyframes tuck {
    0%,
    30%,
    85%,
    100% {
      transform: none;
    }
    45%,
    70% {
      transform: translateX(100%);
    }
  }
  @keyframes toast {
    from {
      opacity: 0;
      transform: translateX(-40px);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .tuck.hides,
    .toast {
      animation: none;
    }
    .layer,
    .day,
    .tuck,
    .widget,
    .views span {
      transition: none;
    }
  }
</style>
