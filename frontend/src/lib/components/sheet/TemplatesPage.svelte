<script lang="ts">
import { untrack } from "svelte";
import { timeText } from "../../dates";
import { ownColor } from "../../eventColors";
import { lengthLabel } from "../../eventDraft";
import { errorText, t } from "../../i18n";
import type { Calendar, EventTemplate } from "../../types";
import PageHeader from "./PageHeader.svelte";

/** The saved events to start from, and saving the form as one. */
interface Props {
  /** The form's title: the name offered for a new template. */
  title: string;
  calendars: Calendar[];
  load: () => Promise<EventTemplate[]>;
  /** Saves the form under this name. */
  onsave: (name: string) => Promise<EventTemplate[]>;
  ondelete: (id: string) => Promise<EventTemplate[]>;
  /** Left out where they cannot be used (when changing an event). */
  onpick?: (template: EventTemplate) => void;
  onback: () => void;
}

let { title, calendars, load, onsave, ondelete, onpick, onback }: Props = $props();

let templates = $state.raw<EventTemplate[] | null>(null);
let error = $state<string | null>(null);
let busy = $state(false);
let name = $state(untrack(() => title.trim().slice(0, 100)));
const replaces = $derived(
  templates?.some((x) => x.name.toLowerCase() === name.trim().toLowerCase()) ?? false,
);

async function run(action: () => Promise<EventTemplate[]>): Promise<void> {
  if (busy) return;
  busy = true;
  error = null;
  try {
    templates = await action();
  } catch (err) {
    error = errorText(err);
  } finally {
    busy = false;
  }
}
run(untrack(() => load));

function detail(template: EventTemplate): string {
  if (template.allDay) return t("All day");
  const length = template.minutes ? lengthLabel(template.minutes) : "";
  const start = template.startTime ? timeText(new Date(`2000-01-01T${template.startTime}:00`)) : "";
  return [start, length].filter(Boolean).join(" · ");
}
const color = (x: EventTemplate) =>
  ownColor(x) ?? calendars.find((c) => c.id === x.calendarId)?.color ?? "var(--color-muted)";
</script>

<div class="page">
  <PageHeader title={t("Templates")} {onback} />
  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if templates?.length}
    <ul>
      {#each templates as template (template.id)}
        <li>
          <button type="button" class="pick" disabled={!onpick} onclick={() => onpick?.(template)}>
            <span class="dot" style:background={color(template)}></span>
            <span class="name">{template.name}</span>
            <span class="detail">{detail(template)}</span>
          </button>
          <button
            type="button"
            class="remove"
            aria-label={t`Delete ${template.name}`}
            title={t("Delete")}
            disabled={busy}
            onclick={() => run(() => ondelete(template.id))}
          >
            <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M6 6l8 8M14 6l-8 8" /></svg>
          </button>
        </li>
      {/each}
    </ul>
  {:else if templates}
    <p class="hint">{t("No templates yet. Fill in an event, then save it here to use it again.")}</p>
  {/if}

  <form
    class="save"
    onsubmit={(e) => {
      e.preventDefault();
      if (name.trim()) run(() => onsave(name));
    }}
  >
    <input
      placeholder={t("Name of the template")}
      aria-label={t("Name of the template")}
      maxlength="100"
      bind:value={name}
    />
    <button type="submit" disabled={busy || !name.trim()}>{replaces ? t("Replace") : t("Save")}</button>
  </form>
  <p class="hint small">{t("Saves what the form has now, all but the day.")}</p>
</div>

<style>
  .page {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  ul {
    margin: 0;
    padding: 0;
    list-style: none;
    border-radius: 14px;
    background: var(--sheet-card);
    overflow: hidden;
  }
  li {
    display: flex;
    align-items: center;
    padding-right: 10px;
  }
  li + li {
    border-top: 1px solid color-mix(in srgb, var(--text) 7%, transparent);
  }
  .pick {
    display: flex;
    flex: 1;
    align-items: center;
    gap: 10px;
    min-width: 0;
    min-height: 44px;
    padding: 0 6px 0 14px;
    font-size: 14px;
    text-align: left;
  }
  .pick:enabled:hover,
  .remove:hover {
    background: color-mix(in srgb, var(--text) 5%, transparent);
  }
  .dot {
    width: 9px;
    height: 9px;
    flex-shrink: 0;
    border-radius: 50%;
  }
  .name {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .detail {
    color: var(--color-muted);
    font-size: 12.5px;
    white-space: nowrap;
  }
  .remove {
    display: grid;
    place-items: center;
    width: 28px;
    height: 28px;
    flex-shrink: 0;
    border-radius: 50%;
  }
  .remove svg {
    width: 12px;
    height: 12px;
    stroke: var(--text);
    stroke-width: 2;
    stroke-linecap: round;
  }
  .save {
    display: flex;
    gap: 8px;
  }
  input {
    flex: 1;
    box-sizing: border-box;
    min-width: 0;
    height: 38px;
    padding: 0 14px;
    border: 0;
    border-radius: 12px;
    background: var(--sheet-card);
    color: var(--text);
    font: inherit;
    font-size: 14px;
    outline: none;
    user-select: text;
  }
  input::placeholder {
    color: var(--off-text);
  }
  .save button {
    height: 38px;
    padding: 0 16px;
    border-radius: 12px;
    background: var(--color-blue);
    color: var(--on-accent);
    font-size: 14px;
    font-weight: 600;
  }
  .save button:disabled {
    background: var(--sheet-card);
    color: var(--off-text);
  }
  .hint {
    margin: 0;
    color: var(--color-muted);
    font-size: 13px;
  }
  .small {
    font-size: 12px;
  }
  .error {
    margin: 0;
    color: var(--error-text);
    font-size: 13px;
  }
</style>
