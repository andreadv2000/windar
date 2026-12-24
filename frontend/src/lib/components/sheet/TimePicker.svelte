<script lang="ts">
import { onMount } from "svelte";
import { hourLabel } from "../../calendarView";
import { t } from "../../i18n";
import { prefs } from "../../prefs.svelte";

/** Hour and minute columns shown under a row to pick a time. */
interface Props {
  /** HH:mm */
  value: string;
  onpick: (value: string) => void;
}

let { value, onpick }: Props = $props();

const HOURS = Array.from({ length: 24 }, (_, i) => i);
const MINUTES = Array.from({ length: 12 }, (_, i) => i * 5);
const pad = (n: number) => String(n).padStart(2, "0");

const hour = $derived(Number.parseInt(value.slice(0, 2), 10) || 0);
const minute = $derived(Number.parseInt(value.slice(3, 5), 10) || 0);

let columns: HTMLElement;

onMount(() => {
  // Center the chosen values in their columns.
  for (const el of columns.querySelectorAll<HTMLElement>("[aria-selected='true']")) {
    el.parentElement?.scrollTo({ top: el.offsetTop - 52 });
  }
});
</script>

<div class="picker" bind:this={columns}>
  <div class="column" role="listbox" aria-label={t("Hour")}>
    {#each HOURS as h (h)}
      <button
        type="button"
        role="option"
        aria-selected={h === hour}
        onclick={() => onpick(`${pad(h)}:${pad(minute)}`)}
      >
        {prefs.timeFormat === "24h" ? pad(h) : hourLabel(h)}
      </button>
    {/each}
  </div>
  <span class="colon">:</span>
  <div class="column" role="listbox" aria-label={t("Minute")}>
    {#each MINUTES as m (m)}
      <button
        type="button"
        role="option"
        aria-selected={m === minute}
        onclick={() => onpick(`${pad(hour)}:${pad(m)}`)}
      >
        {pad(m)}
      </button>
    {/each}
    {#if !MINUTES.includes(minute)}
      <!-- a time that is not on the 5-minute grid stays visible -->
      <button type="button" role="option" aria-selected="true">{pad(minute)}</button>
    {/if}
  </div>
</div>

<style>
  .picker {
    display: flex;
    justify-content: center;
    align-items: center;
    gap: 6px;
    padding: 8px 12px;
  }
  .column {
    position: relative;
    display: flex;
    flex-direction: column;
    width: 64px;
    height: 136px;
    overflow-y: auto;
    scrollbar-width: none;
  }
  .column button {
    flex-shrink: 0;
    height: 32px;
    border-radius: 8px;
    font-size: 16px;
    font-variant-numeric: tabular-nums;
    color: var(--text-soft);
  }
  .column button:hover {
    background: color-mix(in srgb, var(--text) 6%, transparent);
  }
  .column button[aria-selected="true"] {
    background: var(--sheet-3);
    color: var(--text);
    font-weight: 700;
  }
  .colon {
    font-size: 18px;
    font-weight: 700;
  }
</style>
