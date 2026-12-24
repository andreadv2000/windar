<script lang="ts">
import { isSameDay } from "date-fns";
import { timeText } from "../../dates";
import type { Colored } from "../../eventColors";
import { format, t } from "../../i18n";
import type { CalendarEvent, City, HelpTopic, WeatherReport } from "../../types";
import { shortTime } from "../../viewLayout";
import {
  caughtEvent,
  chartEvents,
  chartHours,
  chartOf,
  daySummary,
  dayWeather,
  degrees,
  fallOf,
  hoursLeft,
  hourText,
  POSSIBLE,
  SLOTS,
  skyOf,
  skyText,
} from "../../weather";
import CityPicker from "./CityPicker.svelte";
import WeatherIcon from "./WeatherIcon.svelte";

/**
 * The weather of a day: now or as a whole, hour by hour with the day's events on the same line, and the
 * days ahead. Without a city it asks for one.
 */
interface Props {
  report: WeatherReport;
  day: Date;
  now: Date;
  events: CalendarEvent[];
  eventColor: (event: Colored) => string;
  search: (query: string) => Promise<City[]>;
  oncity: (city: City | null) => Promise<void>;
  /** To a day of the calendar. */
  onday: (day: Date) => void;
  onhelp: (topic: HelpTopic) => void;
}

let { report, day, now, events, eventColor, search, oncity, onday, onhelp }: Props = $props();

const LINE_HEIGHT = 84;
/** Of the tallest bar, for 100%. */
const BAR_HEIGHT = 38;
const LANE_HEIGHT = 23;

let choosing = $state(false);
let width = $state(388);
let hour = $state(0);
let slots = $state<HTMLButtonElement[]>([]);

const forecast = $derived(report.forecast);
const isToday = $derived(isSameDay(day, now));
const whole = $derived(dayWeather(forecast, day));
const left = $derived(forecast ? hoursLeft(forecast, day, now) : []);
const fall = $derived(fallOf(left));
const hours = $derived(forecast ? chartHours(forecast, day, now, report.offline) : []);
const chart = $derived(chartOf(hours, width, LINE_HEIGHT));
const placed = $derived(chartEvents(events, hours, width));
const lanes = $derived(Math.max(1, ...placed.map((p) => p.lane + 1)));
const caught = $derived(caughtEvent(events, hours, now));
/** The hour pointed at; the hours move on while the panel is open. */
const at = $derived(Math.min(hour, hours.length - 1));
const step = $derived(width / SLOTS);

const ahead = $derived((forecast?.days ?? []).filter((d) => d.day >= now || isSameDay(d.day, now)));
const lowest = $derived(Math.min(...ahead.map((d) => d.low)));
const span = $derived(Math.max(1, Math.max(...ahead.map((d) => d.high)) - lowest));

function onslotkey(e: KeyboardEvent): void {
  const move = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
  if (!move) return;
  e.preventDefault();
  e.stopPropagation(); // these move the calendar
  slots[Math.max(0, Math.min(hours.length - 1, at + move))]?.focus();
}

async function pick(city: City | null): Promise<void> {
  await oncity(city);
  choosing = false;
}
</script>

{#if !report.city || choosing}
  <CityPicker city={report.city} {search} onpick={pick} onback={() => (choosing = false)} />
{:else}
  <div class="panel">
    {#if forecast && whole && hours.length}
      <div class="top">
        <WeatherIcon sky={isToday ? skyOf(forecast.code, forecast.isDay) : skyOf(whole.code)} size={58} />
        <div class="deg">{degrees(isToday ? forecast.temperature : whole.high)}</div>
        <p>
          <b
            >{isToday
              ? t`${skyText(forecast.code)}, feels like ${degrees(forecast.feelsLike)}`
              : format(day, "EEE, MMM d")}</b
          >{daySummary(left, isToday)}
        </p>
      </div>
      <div class="facts">
        <span>{fall.snow ? t("Snow") : t("Rain")} <b>{Math.round(fall.chance)}%</b></span>
        <span>{t("Wind")} <b>{Math.round(isToday ? forecast.wind : whole.wind)} km/h</b></span>
        {#if whole.sunset}<span>{t("Sunset")} <b>{timeText(whole.sunset)}</b></span>{/if}
      </div>

      <div class="sec">
        <span>{isToday ? t("Next hours") : t("During the day")}</span>
        <span class="read">{hourText(hours[at], isToday && at === 0)}</span>
      </div>
      <div class="chart" bind:clientWidth={width} style:height="{LINE_HEIGHT + 4 + lanes * LANE_HEIGHT + 20}px">
        {#each hours as h, i (h.time.getTime())}
          <div
            class="bar"
            style:left="{chart.points[i].x - 10}px"
            style:top="{LINE_HEIGHT - ((h.rainChance ?? 0) / 100) * BAR_HEIGHT}px"
            style:height="{((h.rainChance ?? 0) / 100) * BAR_HEIGHT}px"
          ></div>
        {/each}
        <svg viewBox="0 0 {width} {LINE_HEIGHT}" height={LINE_HEIGHT} aria-hidden="true">
          <path class="area" d={chart.area} /><path class="line" d={chart.line} />
        </svg>
        {#each placed as p (p.event.id)}
          <div
            class="event glass"
            style:--c={eventColor(p.event)}
            style:left="{p.left}px"
            style:width="{p.width}px"
            style:top="{LINE_HEIGHT + 4 + p.lane * LANE_HEIGHT}px"
          >
            {p.event.title}
          </div>
        {/each}
        {#each hours as h, i (h.time.getTime())}
          {#if i % 2 === 0}
            <div class="label" style:left="{chart.points[i].x - 24}px">
              {i === 0 && isToday ? t("Now") : shortTime(h.time)}
            </div>
          {/if}
        {/each}
        <div class="dot" style:left="{chart.points[at].x}px" style:top="{chart.points[at].y}px"></div>
        {#each hours as h, i (h.time.getTime())}
          <button
            class="slot"
            class:on={i === at}
            bind:this={slots[i]}
            style:left="{i * step}px"
            style:width="{step}px"
            tabindex={i === at ? 0 : -1}
            aria-label={hourText(h, isToday && i === 0)}
            onmouseenter={() => (hour = i)}
            onfocus={() => (hour = i)}
            onkeydown={onslotkey}
          ></button>
        {/each}
      </div>
      {#if caught}
        <div class="tip">
          <WeatherIcon sky={caught.snow ? "snow" : "rain"} size={18} />
          <span
            >{caught.snow
              ? t`Snow is likely when ${caught.event.title} starts, at ${shortTime(caught.event.start)}`
              : t`Rain is likely when ${caught.event.title} starts, at ${shortTime(caught.event.start)}`}</span
          >
        </div>
      {/if}

      <div class="sec ahead"><span>{t("Next 7 days")}</span></div>
      <div class="days">
        {#each ahead as d (d.day.getTime())}
          {@const rain = Math.round(fallOf(hoursLeft(forecast, d.day, now)).chance)}
          <button class="row" onclick={() => onday(d.day)}>
            <b>{isSameDay(d.day, now) ? t("Today") : format(d.day, "EEE d")}</b>
            <WeatherIcon sky={skyOf(d.code)} size={20} />
            <i>{rain >= POSSIBLE ? `${rain}%` : ""}</i>
            <em>{degrees(d.low)}</em>
            <u aria-hidden="true"
              ><s
                style:left="{((d.low - lowest) / span) * 100}%"
                style:width="{Math.max(4, ((d.high - d.low) / span) * 100)}%"
              ></s></u
            >
            <em class="high">{degrees(d.high)}</em>
          </button>
        {/each}
      </div>
    {:else}
      <p class="nothing" role="status">
        {report.offline || forecast
          ? t("No connection to Open-Meteo. Windar tries again by itself.")
          : t("Asking for the weather…")}
      </p>
    {/if}

    <div class="foot">
      <span
        >{report.city.name}{#if forecast}{" · "}{report.offline
            ? t`offline, last updated ${isSameDay(forecast.fetchedAt, now) ? "" : `${format(forecast.fetchedAt, "EEE d")}, `}${timeText(forecast.fetchedAt)}`
            : t`updated ${timeText(forecast.fetchedAt)}`}{/if}</span
      >
      <button class="link" onclick={() => (choosing = true)}>{t("Change city")}</button>
    </div>
    <div class="source">
      <button class="link" onclick={() => onhelp("open_meteo")}>Weather data by Open-Meteo.com</button>
      <button class="link" onclick={() => onhelp("weather_licence")}>CC BY 4.0</button>
    </div>
  </div>
{/if}

<style>
  .panel {
    padding: 16px 18px 12px;
  }
  .top {
    display: flex;
    align-items: center;
    gap: 14px;
  }
  .deg {
    font-family: var(--font-display);
    font-size: 42px;
    font-weight: 700;
    line-height: 46px;
    letter-spacing: -0.02em;
    font-variant-numeric: tabular-nums;
  }
  .top p {
    margin: 0;
    font-size: 14px;
    line-height: 19px;
    color: var(--text-soft);
  }
  .top b {
    display: block;
    font-size: 15px;
    font-weight: 700;
    color: var(--text);
  }
  .facts {
    display: flex;
    gap: 20px;
    margin-top: 10px;
    font-size: 13px;
    color: var(--muted);
  }
  .facts b {
    font-weight: 600;
    color: var(--text);
  }
  .sec {
    display: flex;
    justify-content: space-between;
    margin: 14px 0 6px;
    font-size: 13px;
    font-weight: 600;
    line-height: 18px;
    color: var(--muted);
  }
  .sec.ahead {
    margin: 12px 0 3px;
  }
  .read {
    color: var(--text);
    font-variant-numeric: tabular-nums;
  }
  .chart {
    position: relative;
  }
  .chart > * {
    position: absolute;
  }
  .chart svg {
    left: 0;
    top: 0;
    width: 100%;
    overflow: visible;
  }
  .line {
    fill: none;
    stroke: var(--sun);
    stroke-width: 2.4;
    stroke-linecap: round;
  }
  .area {
    fill: var(--sun);
    opacity: 0.12;
  }
  .bar {
    width: 20px;
    border-radius: 5px 5px 0 0;
    background: var(--rain);
    opacity: 0.5;
  }
  .event {
    height: 21px;
    box-sizing: border-box;
    padding: 0 7px;
    border-radius: 7px;
    font-size: 12px;
    font-weight: 600;
    line-height: 21px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .label {
    bottom: 0;
    width: 48px;
    font-size: 12px;
    line-height: 16px;
    text-align: center;
    white-space: nowrap;
    color: var(--muted);
  }
  .dot {
    width: 9px;
    height: 9px;
    margin: -4.5px 0 0 -4.5px;
    border-radius: 50%;
    background: var(--sun);
    box-shadow: 0 0 0 3px var(--card);
    transition:
      left 120ms ease,
      top 120ms ease;
  }
  .slot {
    top: 0;
    bottom: 0;
    padding: 0;
    border: 0;
    border-radius: 9px;
    background: none;
  }
  .slot.on {
    background: color-mix(in srgb, var(--text) 9%, transparent);
  }
  .tip {
    display: flex;
    align-items: center;
    gap: 9px;
    margin-top: 8px;
    padding: 8px 11px;
    border-radius: 11px;
    background: color-mix(in srgb, var(--rain) 15%, transparent);
    font-size: 13.5px;
    line-height: 18px;
  }
  .days {
    margin: 0 -8px;
  }
  .row {
    display: flex;
    align-items: center;
    width: 100%;
    height: 28px;
    padding: 0 8px;
    border: 0;
    border-radius: 9px;
    background: none;
    font-size: 14px;
    text-align: left;
    font-variant-numeric: tabular-nums;
  }
  .row:hover {
    background: var(--raised-2);
  }
  .row b {
    width: 86px;
    font-weight: 600;
  }
  .row i {
    width: 50px;
    font-size: 12.5px;
    font-style: normal;
    font-weight: 600;
    text-align: center;
    color: var(--rain);
  }
  .row em {
    width: 32px;
    font-style: normal;
    text-align: right;
    color: var(--muted);
  }
  .row .high {
    font-weight: 600;
    color: var(--text);
  }
  .row u {
    position: relative;
    flex: 1;
    height: 5px;
    margin: 0 6px 0 12px;
    border-radius: 9px;
    background: var(--raised-2);
    text-decoration: none;
  }
  .row:hover u {
    background: var(--edge-2);
  }
  .row s {
    position: absolute;
    top: 0;
    bottom: 0;
    border-radius: 9px;
    background: linear-gradient(90deg, var(--rain), var(--sun));
  }
  .nothing {
    margin: 4px 0 0;
    font-size: 14px;
    line-height: 20px;
    color: var(--text-soft);
  }
  .foot,
  .source {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    font-size: 12.5px;
    color: var(--muted);
  }
  .foot {
    margin-top: 8px;
    padding-top: 9px;
    border-top: 1px solid var(--line);
  }
  .source {
    margin-top: 5px;
    font-size: 11.5px;
  }
  .link {
    flex: none;
    padding: 0;
    border: 0;
    background: none;
  }
  .link:hover {
    color: var(--text);
    text-decoration: underline;
  }
  @media (prefers-reduced-motion: reduce) {
    .dot {
      transition: none;
    }
  }
</style>
