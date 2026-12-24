<script lang="ts">
import { addDays, startOfDay } from "date-fns";
import { untrack } from "svelte";
import { busyTimes, freeDayLabel, freeTimes } from "../../availability";
import { timeText } from "../../dates";
import { errorText, t } from "../../i18n";
import type { CalendarEvent, DateRange } from "../../types";
import PageHeader from "./PageHeader.svelte";
import Switch from "./Switch.svelte";

/** The times when the user, and the guests who share theirs, are free. */
interface Props {
  /** How long the event is. */
  minutes: number;
  guests: string[];
  /** The event being changed: it does not take its own time. */
  except: CalendarEvent | null;
  eventsIn: (range: DateRange) => Promise<CalendarEvent[]>;
  busyGuests: (emails: string[], range: DateRange) => Promise<Record<string, DateRange[] | null>>;
  onpick: (start: Date) => void;
  onback: () => void;
}

let { minutes, guests, except, eventsIn, busyGuests, onpick, onback }: Props = $props();

const DAYS = 14;
const now = new Date();
const range: DateRange = { start: startOfDay(now), end: addDays(startOfDay(now), DAYS) };

let own = $state.raw<DateRange[] | null>(null);
let theirs = $state.raw<DateRange[]>([]);
/** The guests whose times are not known. */
let unknown = $state.raw<string[]>([]);
let loading = $state(true);
let error = $state<string | null>(null);
/** Why the guests' times are missing. */
let guestError = $state<string | null>(null);
let wide = $state(false);

const list = $derived(own ? freeTimes([...own, ...theirs], minutes, now, DAYS, wide) : []);

async function load(): Promise<void> {
  const mine = eventsIn(range).then(
    (events) => (own = busyTimes(events, except)),
    (err: unknown) => (error = errorText(err)),
  );
  const others = guests.length
    ? busyGuests(guests, range).then(
        (found) => {
          theirs = Object.values(found).flatMap((spans) => spans ?? []);
          unknown = guests.filter((email) => !found[email]);
        },
        (err: unknown) => (guestError = errorText(err)),
      )
    : null;
  await Promise.all([mine, others]);
  loading = false;
}
untrack(load);
</script>

<div class="page">
  <PageHeader title={t("Find a time")} {onback} />
  <div class="wide">
    <span>{t("Also evenings and weekends")}</span>
    <Switch bind:checked={wide} label={t("Also evenings and weekends")} />
  </div>
  {#if guestError}
    <p class="hint">{t`Only your own calendar is checked. ${guestError}`}</p>
  {:else if unknown.length}
    <p class="hint">{t`These guests do not share when they are busy: ${unknown.join(", ")}`}</p>
  {/if}
  {#if error}
    <p class="error" role="alert">{error}</p>
  {:else if loading}
    <p class="hint">{t("Searching…")}</p>
  {:else}
    {#each list as { day, starts } (day.getTime())}
      <section>
        <h4>{freeDayLabel(day, now)}</h4>
        <div class="times">
          {#each starts as start (start.getTime())}
            <button type="button" onclick={() => onpick(start)}>{timeText(start)}</button>
          {/each}
        </div>
      </section>
    {:else}
      <p class="hint">{t("No free time that long in the next two weeks.")}</p>
    {/each}
  {/if}
</div>

<style>
  .page {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .wide {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    min-height: 44px;
    padding: 0 14px;
    border-radius: 14px;
    background: var(--sheet-card);
    font-size: 14px;
  }
  h4 {
    margin: 4px 0 8px;
    color: var(--color-muted);
    font-size: 12.5px;
    font-weight: 600;
  }
  .times {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .times button {
    height: 32px;
    padding: 0 12px;
    border-radius: 9px;
    background: var(--sheet-card);
    font-size: 13.5px;
    font-variant-numeric: tabular-nums;
  }
  .times button:hover {
    background: var(--color-blue);
    color: var(--on-accent);
  }
  .hint {
    margin: 0;
    color: var(--color-muted);
    font-size: 13px;
  }
  .error {
    margin: 0;
    color: var(--error-text);
    font-size: 13px;
  }
</style>
