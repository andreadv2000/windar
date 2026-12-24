<script lang="ts">
import { addMonths, isSameDay, isSameMonth, isValid, parse, startOfMonth } from "date-fns";
import { chunk, dayKey, monthGrid, weekdayLabels } from "../../dates";
import { format, t } from "../../i18n";

/** A month calendar shown under a row to pick a day. */
interface Props {
  /** yyyy-MM-dd */
  value: string;
  onpick: (value: string) => void;
}

let { value, onpick }: Props = $props();

const selected = $derived(parse(value, "yyyy-MM-dd", new Date()));
const today = new Date();
// svelte-ignore state_referenced_locally
let month = $state(startOfMonth(isValid(selected) ? selected : today));
const weeks = $derived(chunk(monthGrid(month), 7));
</script>

<div class="picker">
  <div class="nav">
    <span class="title">{format(month, "MMMM yyyy")}</span>
    <button type="button" class="arrow" aria-label={t("Previous month")} onclick={() => (month = addMonths(month, -1))}>
      <svg viewBox="0 0 12 20" aria-hidden="true"><path d="M10 2 2 10l8 8" /></svg>
    </button>
    <button type="button" class="arrow" aria-label={t("Next month")} onclick={() => (month = addMonths(month, 1))}>
      <svg viewBox="0 0 12 20" aria-hidden="true"><path d="m2 2 8 8-8 8" /></svg>
    </button>
  </div>
  <div class="grid" role="grid" aria-label={format(month, "MMMM yyyy")}>
    <div class="row labels" aria-hidden="true">
      {#each weekdayLabels() as label, i (i)}<span>{label}</span>{/each}
    </div>
    {#each weeks as week (dayKey(week[0]))}
      <div class="row" role="row">
        {#each week as day (dayKey(day))}
          <button
            type="button"
            role="gridcell"
            class="day"
            class:other={!isSameMonth(day, month)}
            class:today={isSameDay(day, today)}
            class:selected={isValid(selected) && isSameDay(day, selected)}
            aria-label={format(day, "EEEE, MMMM d, yyyy")}
            aria-selected={isValid(selected) && isSameDay(day, selected)}
            onclick={() => onpick(format(day, "yyyy-MM-dd"))}
          >
            {format(day, "d")}
          </button>
        {/each}
      </div>
    {/each}
  </div>
</div>

<style>
  .picker {
    padding: 8px 12px 12px;
  }
  .nav {
    display: flex;
    align-items: center;
    gap: 4px;
    height: 32px;
  }
  .title {
    flex: 1;
    font-size: 14px;
    font-weight: 700;
  }
  .arrow {
    display: grid;
    place-items: center;
    width: 28px;
    height: 28px;
    border-radius: 50%;
  }
  .arrow:hover {
    background: color-mix(in srgb, var(--text) 8%, transparent);
  }
  .arrow svg {
    width: 7px;
    height: 12px;
    fill: none;
    stroke: var(--color-blue);
    stroke-width: 2.6;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .row {
    display: grid;
    grid-template-columns: repeat(7, 1fr);
    justify-items: center;
  }
  .labels {
    margin: 4px 0 2px;
    font-size: 11px;
    font-weight: 600;
    color: var(--color-muted);
  }
  .day {
    width: 32px;
    height: 32px;
    border-radius: 50%;
    font-size: 14px;
    font-variant-numeric: tabular-nums;
  }
  .day:hover {
    background: color-mix(in srgb, var(--text) 8%, transparent);
  }
  .day.other {
    color: var(--color-dim);
  }
  .day.today {
    color: var(--color-blue);
    font-weight: 700;
  }
  .day.selected {
    background: var(--color-blue);
    color: var(--on-accent);
    font-weight: 700;
  }
</style>
