<script lang="ts">
import { untrack } from "svelte";
import { EXPORT_PERIODS, type ExportPeriod, periodLabel, periodRange } from "../../exportPeriod";
import { count, errorText, t } from "../../i18n";
import type { Calendar, DataSource, DateRange } from "../../types";
import Select from "./Select.svelte";

/** Which events to save as an .ics file: the days and the calendars. */
interface Props {
  calendars: Calendar[];
  /** The days on screen, and their title. */
  shown: DateRange;
  title: string;
  cursor: Date;
  today: Date;
  source: Pick<DataSource, "exportEvents">;
  onsaved: (events: number) => void;
  onclose: () => void;
}

let { calendars, shown, title, cursor, today, source, onsaved, onclose }: Props = $props();

let period = $state<ExportPeriod>("shown");
let chosen = $state(untrack(() => calendars.map((c) => c.id)));
let busy = $state(false);
let error = $state<string | null>(null);

async function save(): Promise<void> {
  if (busy || !chosen.length) return;
  busy = true;
  error = null;
  try {
    const name = period === "shown" ? title : periodLabel(period, title, cursor);
    const saved = await source.exportEvents(
      periodRange(period, shown, cursor, today),
      $state.snapshot(chosen),
      `Windar ${name}`,
    );
    if (saved !== null) onsaved(saved);
  } catch (err) {
    error = errorText(err);
  } finally {
    busy = false;
  }
}
</script>

<div class="sheet">
  <header>
    <h2>{t("Export events")}</h2>
    <p>{t("Saves an .ics file that any calendar app can open.")}</p>
  </header>
  <div class="to">
    <span>{t("Days")}</span>
    <Select
      label={t("Days")}
      value={period}
      options={EXPORT_PERIODS.map((p) => ({ value: p, label: periodLabel(p, title, cursor) }))}
      onpick={(p) => (period = p)}
    />
  </div>
  {#if calendars.length}
    <ul aria-label={t("Calendars")}>
      {#each calendars as calendar (calendar.id)}
        <li>
          <label>
            <input type="checkbox" value={calendar.id} bind:group={chosen} disabled={busy} />
            <span class="dot" style:background={calendar.color}></span>
            <span class="name">{calendar.name}</span>
          </label>
        </li>
      {/each}
    </ul>
  {:else}
    <p>{t("No calendars yet")}</p>
  {/if}
  {#if error}<p class="error" role="alert">{error}</p>{/if}
  <footer>
    <button class="secondary" disabled={busy} onclick={onclose}>{t("Cancel")}</button>
    <button class="primary" disabled={busy || !chosen.length} onclick={save}>
      {busy ? t("Saving…") : t`Export ${count(chosen.length, "calendar")}`}
    </button>
  </footer>
</div>

<style>
  .sheet {
    display: flex;
    flex-direction: column;
    gap: 14px;
    max-height: inherit;
    box-sizing: border-box;
    padding: 20px;
    border-radius: 18px;
    background: var(--menu);
    box-shadow: 0 16px 48px rgb(0 0 0 / 0.35);
  }
  h2,
  p,
  ul {
    margin: 0;
    padding: 0;
  }
  h2 {
    font-size: 18px;
    font-weight: 700;
  }
  p {
    color: var(--text-dim);
    font-size: 13px;
  }
  .to {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    font-weight: 600;
  }
  ul {
    min-height: 0;
    overflow-y: auto;
    border-radius: 12px;
    background: var(--tile);
    list-style: none;
  }
  li + li {
    border-top: 1px solid var(--edge);
  }
  label {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 11px 14px;
  }
  label:hover {
    background: var(--raised);
  }
  input {
    flex-shrink: 0;
    width: 17px;
    height: 17px;
    margin: 0;
    accent-color: var(--blue);
  }
  .dot {
    width: 9px;
    height: 9px;
    flex-shrink: 0;
    border-radius: 50%;
  }
  .name {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .error {
    padding: 9px 14px;
    border-radius: 10px;
    background: var(--error-bg);
    color: var(--error-text);
    font-size: 14px;
  }
  footer {
    display: flex;
    justify-content: flex-end;
    gap: 8px;
  }
  footer button {
    height: 38px;
    padding: 0 18px;
    border: 0;
    border-radius: 999px;
    font-size: 14px;
    font-weight: 600;
  }
  footer button:disabled {
    opacity: 0.5;
  }
  .secondary {
    background: var(--raised-2);
  }
  .primary {
    background: var(--blue);
    color: var(--on-accent);
  }
</style>
