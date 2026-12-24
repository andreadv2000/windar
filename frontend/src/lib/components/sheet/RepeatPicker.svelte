<script lang="ts">
import { addMonths, parse } from "date-fns";
import { every, onNthWeekday, repeatLabel, sampleDay, WEEKDAYS, weekdayOf } from "../../eventDraft";
import { count, format, type Noun, shortDate, t } from "../../i18n";
import type { Recurrence, Repeat, Weekday } from "../../types";
import DatePicker from "./DatePicker.svelte";
import PageHeader from "./PageHeader.svelte";
import PickerChip from "./PickerChip.svelte";

/** How an event repeats: how often, on which days and until when. Every change applies at once. */
interface Props {
  value: Repeat | null;
  /** What to call the present repetition when it cannot be shown here (custom, or not known yet). */
  unknown?: string | null;
  /** Whether it is left as it is. */
  kept?: boolean;
  onkeep?: () => void;
  /** yyyy-MM-dd: the day the event is on. */
  start: string;
  onchange: (value: Repeat | null) => void;
  onback: () => void;
}

let { value, unknown = null, kept = false, onkeep, start, onchange, onback }: Props = $props();

const FREQUENCIES: { value: Recurrence | null; label: string; unit: Noun | "" }[] = [
  { value: null, label: t("Never"), unit: "" },
  { value: "daily", label: t("Daily"), unit: "day" },
  { value: "weekly", label: t("Weekly"), unit: "week" },
  { value: "monthly", label: t("Monthly"), unit: "month" },
  { value: "yearly", label: t("Yearly"), unit: "year" },
];
const MAX_INTERVAL = 99;
const MAX_COUNT = 999;

const first = $derived(parse(start, "yyyy-MM-dd", new Date()));
const unit = $derived(FREQUENCIES.find((f) => f.value === value?.freq)?.unit ?? "");
const days = $derived(value?.days.length ? value.days : [weekdayOf(first)]);
const keeping = $derived(unknown !== null && kept);
let pickingDay = $state(false);
/** "week" or "weeks". */
const unitName = (n: number) => (unit ? count(n, unit).replace(/^\d+ /, "") : "");

function set(changes: Partial<Repeat>): void {
  if (value) onchange({ ...value, ...changes });
}

function pickFrequency(freq: Recurrence | null): void {
  if (freq === (value?.freq ?? null) && !keeping) return;
  // The end stays when only the frequency changes.
  onchange(freq && { ...every(freq), until: value?.until ?? null, count: value?.count ?? null });
}

function toggleDay(day: Weekday): void {
  const next = days.includes(day) ? days.filter((d) => d !== day) : [...days, day];
  if (next.length) set({ days: WEEKDAYS.filter((d) => next.includes(d)) });
}

function whole(e: Event, most: number): number | null {
  const n = Math.round(Number((e.currentTarget as HTMLInputElement).value));
  return Number.isFinite(n) && n >= 1 ? Math.min(n, most) : null;
}
</script>

<div class="page">
  <PageHeader title={t("Repeat")} {onback} />

  <div class="group" role="radiogroup" aria-label={t("How often")}>
    {#if unknown !== null}
      <button type="button" class="row" role="radio" aria-checked={kept} onclick={onkeep}>
        {unknown}
        {#if kept}<svg viewBox="0 0 20 20" aria-hidden="true"><path d="m4 10.5 4 4 8-9" /></svg>{/if}
      </button>
    {/if}
    {#each FREQUENCIES as f (f.label)}
      {@const on = !keeping && (value?.freq ?? null) === f.value}
      <button type="button" class="row" role="radio" aria-checked={on} onclick={() => pickFrequency(f.value)}>
        {t(f.label)}
        {#if on}<svg viewBox="0 0 20 20" aria-hidden="true"><path d="m4 10.5 4 4 8-9" /></svg>{/if}
      </button>
    {/each}
  </div>

  {#if value}
    <div class="group">
      <label class="row">
        {t("Every")}
        <span class="number">
          <input
            type="number"
            min="1"
            max={MAX_INTERVAL}
            aria-label={t`Every how many ${unitName(2)}`}
            value={value.interval}
            oninput={(e) => {
              const interval = whole(e, MAX_INTERVAL);
              if (interval) set({ interval });
            }}
          />
          {unitName(value.interval)}
        </span>
      </label>
      {#if value.freq === "weekly"}
        <div class="row days" role="group" aria-label={t("Days")}>
          {#each WEEKDAYS as day (day)}
            <button
              type="button"
              class="day"
              aria-pressed={days.includes(day)}
              aria-label={format(sampleDay(day), "EEEE")}
              onclick={() => toggleDay(day)}>{format(sampleDay(day), "EEEEE")}</button
            >
          {/each}
        </div>
      {:else if value.freq === "monthly"}
        {#each [false, true] as onWeekday (onWeekday)}
          <button
            type="button"
            class="row"
            role="radio"
            aria-checked={value.onWeekday === onWeekday}
            onclick={() => set({ onWeekday })}
          >
            {onWeekday ? onNthWeekday(first) : t`On day ${format(first, "d")}`}
            {#if value.onWeekday === onWeekday}
              <svg viewBox="0 0 20 20" aria-hidden="true"><path d="m4 10.5 4 4 8-9" /></svg>
            {/if}
          </button>
        {/each}
      {/if}
    </div>

    <div class="group" role="radiogroup" aria-label={t("Ends")}>
      <button
        type="button"
        class="row"
        role="radio"
        aria-checked={!value.until && !value.count}
        onclick={() => set({ until: null, count: null })}
      >
        {t("Never ends")}
        {#if !value.until && !value.count}
          <svg viewBox="0 0 20 20" aria-hidden="true"><path d="m4 10.5 4 4 8-9" /></svg>
        {/if}
      </button>
      <div class="row">
        <button
          type="button"
          class="plain"
          role="radio"
          aria-checked={value.until !== null}
          onclick={() => set({ until: value.until ?? format(addMonths(first, 3), "yyyy-MM-dd"), count: null })}
          >{t("Ends on a date")}</button
        >
        {#if value.until}
          <PickerChip
            ariaLabel={t("Last day")}
            label={shortDate(parse(value.until, "yyyy-MM-dd", new Date()))}
            active={pickingDay}
            ontoggle={() => (pickingDay = !pickingDay)}
          />
        {/if}
      </div>
      {#if value.until && pickingDay}
        <DatePicker
          value={value.until}
          onpick={(until) => {
            set({ until: until < start ? start : until });
            pickingDay = false;
          }}
        />
      {/if}
      <div class="row">
        <button
          type="button"
          class="plain"
          role="radio"
          aria-checked={value.count !== null}
          onclick={() => set({ count: value.count ?? 10, until: null })}>{t("Ends after a number of times")}</button
        >
        {#if value.count}
          <span class="number">
            <input
              type="number"
              min="1"
              max={MAX_COUNT}
              aria-label={t("How many times")}
              value={value.count}
              oninput={(e) => {
                const count = whole(e, MAX_COUNT);
                if (count) set({ count });
              }}
            />
          </span>
        {/if}
      </div>
    </div>
    <p class="summary" role="status">{repeatLabel(value, start)}</p>
  {/if}
</div>

<style>
  .page {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .group {
    display: flex;
    flex-direction: column;
    border-radius: 14px;
    background: var(--sheet-card);
    overflow: hidden;
  }
  .group > :global(* + *) {
    border-top: 1px solid color-mix(in srgb, var(--text) 7%, transparent);
  }
  .row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    min-height: 42px;
    padding: 0 14px;
    font-size: 14px;
    text-align: left;
  }
  button.row:hover {
    background: color-mix(in srgb, var(--text) 5%, transparent);
  }
  .row svg {
    width: 16px;
    height: 16px;
    flex-shrink: 0;
    fill: none;
    stroke: var(--color-blue);
    stroke-width: 2.4;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .plain {
    flex: 1;
    min-height: 42px;
    text-align: left;
    font-size: 14px;
  }
  .plain[aria-checked="true"] {
    color: var(--color-blue);
  }
  .number {
    display: flex;
    align-items: center;
    gap: 8px;
    color: var(--color-muted);
  }
  input {
    width: 58px;
    height: 30px;
    box-sizing: border-box;
    padding: 0 8px;
    border: 0;
    border-radius: 8px;
    background: var(--sheet-2);
    color: var(--text);
    font: inherit;
    font-size: 14px;
    text-align: center;
    user-select: text;
  }
  .days {
    padding: 8px 12px;
  }
  .day {
    width: 36px;
    height: 36px;
    border-radius: 50%;
    background: var(--sheet-2);
    font-size: 13px;
    font-weight: 600;
  }
  .day[aria-pressed="true"] {
    background: var(--color-blue);
  }
  .summary {
    margin: 0;
    padding: 0 4px;
    font-size: 13px;
    color: var(--color-muted);
  }
</style>
