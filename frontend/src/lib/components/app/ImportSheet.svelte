<script lang="ts">
import { addDays } from "date-fns";
import { eventTimeLabel } from "../../dates";
import { count, errorText, format, message, t } from "../../i18n";
import { newEventCalendar } from "../../prefs.svelte";
import type { Calendar, CalendarFile, DataSource, FileEvent } from "../../types";
import Select from "./Select.svelte";

/** The events of an .ics file opened with Windar: which ones to add, and to which calendar. */
interface Props {
  file: CalendarFile;
  calendars: Calendar[];
  source: DataSource;
  /** Some were added: the first one's day. */
  onadded: (added: number, day: Date) => void;
  onclose: () => void;
}

let { file, calendars, source, onadded, onclose }: Props = $props();

/** Still to be added, with their places in the file. */
// svelte-ignore state_referenced_locally
let left = $state(file.events.map((event, place) => ({ event, place, chosen: true })));
let picked = $state<string | null>(null);
let busy = $state(false);
let error = $state<string | null>(null);

const calendarId = $derived(picked ?? newEventCalendar(calendars)?.id ?? "");
const chosen = $derived(left.filter((e) => e.chosen));

function when(event: FileEvent): string {
  const last = event.allDay ? addDays(event.end, -1) : event.start;
  const days = last > event.start ? [event.start, last] : [event.start];
  const day = days.map((d) => format(d, "EEE, MMM d, yyyy")).join(" – ");
  const time = eventTimeLabel({ ...event, id: "", calendarId: "", responseStatus: "accepted" }, event.start);
  return [day, time, event.repeats ? t("Repeating event") : ""].filter(Boolean).join(" · ");
}

async function add(): Promise<void> {
  if (busy || !chosen.length || !calendarId) return;
  busy = true;
  error = null;
  const events = chosen;
  try {
    const { added, problem } = await source.importEvents(
      file.id,
      calendarId,
      events.map((e) => e.place),
    );
    if (!problem) {
      onadded(added.length, events[0].event.start);
      return;
    }
    left = left.filter((e) => !added.includes(e.place));
    error = added.length
      ? t`Added ${count(added.length, "event")}, then it stopped: ${message(problem)}`
      : message(problem);
  } catch (err) {
    error = errorText(err);
  } finally {
    busy = false;
  }
}

function focusOnMount(node: HTMLElement): void {
  node.focus();
}
</script>

<div class="sheet">
  <header>
    <h2>{t("Add to calendar")}</h2>
    <p title={file.name}>{file.name}</p>
  </header>

  {#if left.length}
    <ul>
      {#each left as item (item.place)}
        <li>
          <label>
            <input type="checkbox" bind:checked={item.chosen} disabled={busy} />
            <span class="what">
              <strong>{item.event.title}</strong>
              <span>{when(item.event)}</span>
              {#if item.event.location}<span>{item.event.location}</span>{/if}
            </span>
          </label>
        </li>
      {/each}
    </ul>
  {:else}
    <p class="note">{t("There are no events in this file.")}</p>
  {/if}
  {#if file.skipped}
    <p class="note">{t`${count(file.skipped, "event")} could not be read.`}</p>
  {/if}

  {#if !calendars.length}
    <p class="error" role="alert">{t("No calendar to add events to: connect Google Calendar first.")}</p>
  {:else if left.length}
    <div class="to">
      <span>{t("Calendar")}</span>
      <Select
        label={t("Calendar")}
        value={calendarId}
        options={calendars.map((c) => ({ value: c.id, label: c.name, color: c.color }))}
        onpick={(id) => (picked = id)}
      />
    </div>
  {/if}
  {#if error}<p class="error" role="alert">{error}</p>{/if}

  <footer>
    <button class="secondary" disabled={busy} onclick={onclose}>{t("Cancel")}</button>
    {#if left.length && calendars.length}
      <button class="primary" disabled={busy || !chosen.length} onclick={add} use:focusOnMount>
        {busy ? t("Adding…") : t`Add ${count(chosen.length, "event")}`}
      </button>
    {/if}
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
  header p {
    overflow: hidden;
    color: var(--text-dim);
    font-size: 13px;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  ul {
    flex: 0 1 auto;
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
    margin: 2px 0 0;
    accent-color: var(--blue);
  }
  .what {
    display: flex;
    flex-direction: column;
    min-width: 0;
    color: var(--text-dim);
    font-size: 13px;
    overflow-wrap: anywhere;
  }
  .what strong {
    color: var(--text);
    font-size: 15px;
    font-weight: 600;
  }
  .note {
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
