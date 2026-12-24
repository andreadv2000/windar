<script lang="ts">
import { format, parse } from "date-fns";
import { formatInside, language, t } from "../../i18n";
import PageHeader from "./PageHeader.svelte";

/** How a task repeats, in the words Todoist understands: some usual ones, or the user's own. */
interface Props {
  value: string;
  /** yyyy-MM-dd: the task's date. */
  date: string;
  onpick: (value: string) => void;
  onback: () => void;
}

let { value, date, onpick, onback }: Props = $props();

const day = $derived(parse(date, "yyyy-MM-dd", new Date()));
const options = $derived([
  { value: "", label: t("Never") },
  { value: "every day", label: t("Every day") },
  { value: "every weekday", label: t("Every weekday (Mon – Fri)") },
  {
    value: `every ${format(day, "EEEE").toLowerCase()}`,
    label: t`Every week on ${formatInside(day, "EEEE")}`,
  },
  { value: "every 2 weeks", label: t("Every 2 weeks") },
  {
    value: `every ${format(day, "do")}`,
    label: t`Every month on the ${language() === "it" ? format(day, "d") : format(day, "do")}`,
  },
  {
    value: `every ${format(day, "d MMMM").toLowerCase()}`,
    label: t`Every year on ${formatInside(day, "MMMM d")}`,
  },
]);
// svelte-ignore state_referenced_locally
let own = $state(options.some((o) => o.value === value.toLowerCase()) ? "" : value);
</script>

<div class="page">
  <PageHeader title={t("Repeat")} {onback} />
  <div class="group" role="radiogroup" aria-label={t("Repeat")}>
    {#each options as option (option.label)}
      {@const on = value.toLowerCase() === option.value}
      <button type="button" class="row" role="radio" aria-checked={on} onclick={() => onpick(option.value)}>
        {option.label}
        {#if on}<svg viewBox="0 0 20 20" aria-hidden="true"><path d="m4 10.5 4 4 8-9" /></svg>{/if}
      </button>
    {/each}
  </div>
  <form
    class="group own"
    onsubmit={(e) => {
      e.preventDefault();
      if (own.trim()) onpick(own.trim());
    }}
  >
    <input placeholder={t("Another way: every 3 days")} aria-label={t("Another way")} maxlength="200" bind:value={own} />
    <button type="submit" disabled={!own.trim()}>{t("Use")}</button>
  </form>
  <p>{t("Todoist's own words: “every 3 days”, “every mon, thu”, or “every! week” to count from the day you complete it.")}</p>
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
  .row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    min-height: 42px;
    padding: 0 14px;
    font-size: 14px;
    text-align: left;
  }
  .row + .row {
    border-top: 1px solid color-mix(in srgb, var(--text) 7%, transparent);
  }
  .row:hover {
    background: color-mix(in srgb, var(--text) 5%, transparent);
  }
  svg {
    width: 16px;
    height: 16px;
    fill: none;
    stroke: var(--color-blue);
    stroke-width: 2.4;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .own {
    flex-direction: row;
    align-items: center;
    padding-right: 8px;
  }
  input {
    flex: 1;
    min-width: 0;
    height: 42px;
    padding: 0 14px;
    border: 0;
    background: transparent;
    color: var(--text);
    font: inherit;
    font-size: 14px;
    outline: none;
    user-select: text;
  }
  .own button {
    height: 28px;
    padding: 0 12px;
    border-radius: 8px;
    background: var(--color-blue);
    font-size: 13px;
    font-weight: 600;
  }
  .own button:disabled {
    background: var(--sheet-2);
    color: var(--off-text);
  }
  p {
    margin: 0;
    padding: 0 4px;
    font-size: 12.5px;
    color: var(--color-muted);
  }
</style>
