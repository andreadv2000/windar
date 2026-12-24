<script lang="ts">
import { format } from "date-fns";
import { highlightParts, type SearchFilter, type SearchGroup, type SearchHit } from "../../calendarView";
import { timeText } from "../../dates";
import type { Colored } from "../../eventColors";
import { t } from "../../i18n";

/**
 * The results under the toolbar's search field: filter chips, hits grouped by day, the active one
 * (moved with ↑ ↓ in the field) highlighted. Typing stays in the field, which owns the keys.
 */
interface Props {
  query: string;
  groups: SearchGroup[];
  /** Hits of each kind before filtering, for the chips. */
  counts: Record<SearchFilter, number>;
  filter: SearchFilter;
  /** `${kind}${id}` of the hit Enter would open. */
  activeKey: string | null;
  /** Still looking beyond the loaded days. */
  searching: boolean;
  /** What could not be searched. */
  unavailable: string[];
  eventColor: (event: Colored) => string;
  onfilter: (filter: SearchFilter) => void;
  onpick: (hit: SearchHit) => void;
}

let {
  query,
  groups,
  counts,
  filter,
  activeKey,
  searching,
  unavailable,
  eventColor,
  onfilter,
  onpick,
}: Props = $props();

const FILTERS: { value: SearchFilter; label: string }[] = [
  { value: "all", label: t("All") },
  { value: "event", label: t("Events") },
  { value: "task", label: t("Tasks") },
];

const key = (hit: SearchHit) => `${hit.kind}${hit.id}`;

function when(hit: SearchHit): string {
  if (hit.kind === "task") return hit.detail ? t`Task · ${hit.detail}` : t("Task");
  const time = hit.when ? timeText(hit.when) : "";
  return hit.detail ? `${time} · ${hit.detail}` : time;
}

// Keep the active row in view while ↑ ↓ move through a long list.
function scrollIntoView(node: HTMLElement, active: boolean) {
  const show = (on: boolean) => on && node.scrollIntoView({ block: "nearest" });
  show(active);
  return { update: show };
}
</script>

<div class="panel" data-search-results tabindex="-1">
  {#if counts.all === 0}
    <div class="empty" role="status">
      <strong>{searching ? t("Searching…") : t`No results for “${query.trim()}”`}</strong>
      <span>{t("Titles, places and notes, past and future.")}</span>
      {#each unavailable as what (what)}<span>{t`Could not search ${t(what)}.`}</span>{/each}
    </div>
  {:else}
    <div class="chips" role="radiogroup" aria-label={t("Show")}>
      {#each FILTERS as f (f.value)}
        <button
          role="radio"
          aria-checked={filter === f.value}
          class:on={filter === f.value}
          onclick={() => onfilter(f.value)}
        >
          {f.label} <span class="count">{counts[f.value]}</span>
        </button>
      {/each}
      <span class="order" role="status">{searching ? t("Searching further…") : t("Upcoming first")}</span>
    </div>

    <div class="results" role="listbox" aria-label={t("Results")}>
      {#each groups as group (group.label)}
        <div class="day" class:today={group.today} role="presentation">{group.label}</div>
        {#each group.hits as hit (key(hit))}
          <button
            role="option"
            aria-selected={activeKey === key(hit)}
            class="hit"
            class:active={activeKey === key(hit)}
            class:past={group.past}
            use:scrollIntoView={activeKey === key(hit)}
            onclick={() => onpick(hit)}
          >
            {#if hit.kind === "event" && hit.calendarId}
              <span class="dot" style:background={eventColor({ calendarId: hit.calendarId, colorId: hit.colorId })}></span>
            {:else}
              <span class="ring"></span>
            {/if}
            <span class="title"
              >{#each highlightParts(hit.title, query) as part, i (i)}{#if part.hit}<mark>{part.text}</mark>{:else}{part.text}{/if}{/each}</span
            >
            <span class="when">{when(hit)}</span>
          </button>
        {/each}
      {:else}
        <p class="none">{filter === "event" ? t("No events match.") : t("No tasks match.")}</p>
      {/each}
    </div>

    {#if unavailable.length}
      <p class="none">{t`Could not search ${unavailable.map((u) => t(u)).join(", ")}: only what is loaded is shown.`}</p>
    {/if}

    <div class="keys" aria-hidden="true">
      <span><kbd>↑</kbd><kbd>↓</kbd> {t("move")}</span>
      <span><kbd>Enter</kbd> {t("open")}</span>
      <span><kbd>Ctrl</kbd><kbd>Enter</kbd> {t("show day")}</span>
      <span><kbd>Esc</kbd> {t("close")}</span>
    </div>
  {/if}
</div>

<style>
  .panel {
    outline: none;
    padding: 12px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .chips {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .chips button {
    height: 28px;
    padding: 0 12px;
    border: 0;
    border-radius: 999px;
    background: var(--raised-2);
    color: var(--text-soft);
    font-size: 13px;
  }
  .chips button:hover {
    background: var(--raised-2);
  }
  .chips button.on {
    background: var(--accent);
    color: var(--on-accent);
    font-weight: 600;
  }
  .count {
    opacity: 0.75;
  }
  .order {
    margin-left: auto;
    font-size: 12px;
    color: var(--muted);
  }
  .results {
    display: flex;
    flex-direction: column;
    gap: 2px;
    max-height: min(420px, calc(100vh - 190px));
    overflow-y: auto;
  }
  .day {
    padding: 8px 10px 4px;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.06em;
    color: var(--faint);
  }
  .day.today {
    color: var(--soft-text);
  }
  .hit {
    display: flex;
    align-items: center;
    gap: 10px;
    min-height: 38px;
    padding: 6px 10px;
    border: 0;
    border-radius: 10px;
    background: none;
    text-align: left;
  }
  .hit:hover,
  .hit.active {
    background: var(--raised-2);
  }
  .hit.past {
    opacity: 0.65;
  }
  .hit.past.active,
  .hit.past:hover {
    opacity: 1;
  }
  .dot {
    flex-shrink: 0;
    width: 8px;
    height: 8px;
    border-radius: 50%;
  }
  .ring {
    flex-shrink: 0;
    width: 12px;
    height: 12px;
    box-sizing: border-box;
    border: 2px solid #ff9f0a;
    border-radius: 50%;
  }
  .title {
    flex: 1;
    min-width: 0;
    font-size: 14px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  mark {
    padding: 0 1px;
    border-radius: 3px;
    background: rgb(255 59 48 / 0.28);
    color: var(--text);
  }
  .when {
    flex-shrink: 0;
    max-width: 45%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-size: 12px;
    color: var(--muted);
  }
  .keys {
    display: flex;
    flex-wrap: wrap;
    gap: 6px 14px;
    padding: 8px 4px 0;
    border-top: 1px solid var(--edge);
    font-size: 12px;
    color: var(--faint);
  }
  kbd {
    display: inline-block;
    min-width: 12px;
    margin-right: 3px;
    padding: 0 4px;
    border: 1px solid var(--edge);
    border-radius: 4px;
    font: inherit;
    font-size: 11px;
    text-align: center;
  }
  .empty {
    padding: 22px 16px;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 6px;
    text-align: center;
    font-size: 13px;
    color: var(--muted);
  }
  .empty strong {
    font-size: 15px;
    color: var(--text);
  }
  .none {
    margin: 0;
    padding: 12px 10px;
    font-size: 13px;
    color: var(--muted);
  }
</style>
