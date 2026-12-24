<script lang="ts" generics="T">
import { t } from "../../i18n";

/** A full-sheet list to pick one value from (calendar, time zone, repeat, project). */
interface Option {
  value: T;
  label: string;
  detail?: string;
  color?: string;
}

interface Props {
  title: string;
  options: Option[];
  selected: T;
  /** Show a filter field (long lists). */
  searchable?: boolean;
  /** Shown instead of the list, e.g. while loading. */
  message?: string | null;
  onpick: (value: T) => void;
  onback: () => void;
}

let { title, options, selected, searchable = false, message = null, onpick, onback }: Props = $props();
let filter = $state("");

const shown = $derived.by(() => {
  const q = filter.trim().toLowerCase();
  if (!q) return options;
  return options.filter((o) => `${o.label} ${o.detail ?? ""}`.toLowerCase().includes(q));
});

function focusOnMount(node: HTMLInputElement): void {
  node.focus();
}

/** Bring the selected row into view when the list opens. */
function revealIfSelected(node: HTMLElement, isSelected: boolean): void {
  if (isSelected) node.scrollIntoView({ block: "center" });
}
</script>

<div class="picker">
  <header>
    <button type="button" class="back" aria-label={t("Back")} onclick={onback}>
      <svg viewBox="0 0 12 20" aria-hidden="true"><path d="M10 2 2 10l8 8" /></svg>
    </button>
    <h3>{title}</h3>
  </header>

  {#if searchable}
    <input class="search" placeholder={t("Search")} aria-label={t`Search ${title}`} bind:value={filter} use:focusOnMount />
  {/if}

  {#if message}
    <p class="message">{message}</p>
  {:else}
    <ul class="group" role="listbox" aria-label={title}>
      {#each shown as option, i (i)}
        {@const isSelected = option.value === selected}
        <li role="option" aria-selected={isSelected} use:revealIfSelected={isSelected}>
          <button type="button" class="row" onclick={() => onpick(option.value)}>
            {#if option.color}<span class="dot" style:background={option.color}></span>{/if}
            <span class="label">{option.label}</span>
            {#if option.detail}<span class="detail">{option.detail}</span>{/if}
            {#if isSelected}
              <svg class="check" viewBox="0 0 20 20" aria-hidden="true"><path d="m4 10.5 4 4 8-9" /></svg>
            {/if}
          </button>
        </li>
      {:else}
        <li class="empty">{t("No matches")}</li>
      {/each}
    </ul>
  {/if}
</div>

<style>
  .picker {
    display: flex;
    flex-direction: column;
    gap: 12px;
    min-height: 0;
  }
  header {
    display: flex;
    align-items: center;
    gap: 10px;
    height: 34px;
  }
  h3 {
    margin: 0;
    font-size: 17px;
    font-weight: 700;
  }
  .back {
    display: grid;
    place-items: center;
    width: 32px;
    height: 32px;
    border-radius: 50%;
    background: var(--sheet-card);
  }
  .back svg {
    width: 8px;
    height: 14px;
    fill: none;
    stroke: var(--text);
    stroke-width: 2.6;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .search {
    box-sizing: border-box;
    height: 36px;
    padding: 0 14px;
    border: 0;
    border-radius: 10px;
    background: var(--sheet-card);
    color: var(--text);
    font: inherit;
    font-size: 14px;
    outline: none;
    user-select: text;
  }
  .search::placeholder {
    color: var(--off-text);
  }
  .group {
    margin: 0;
    padding: 0;
    list-style: none;
    border-radius: 14px;
    background: var(--sheet-card);
    overflow: hidden;
  }
  li + li {
    border-top: 1px solid color-mix(in srgb, var(--text) 7%, transparent);
  }
  .row {
    display: flex;
    align-items: center;
    gap: 10px;
    width: 100%;
    min-height: 42px;
    padding: 0 14px;
    text-align: left;
    font-size: 14px;
  }
  .row:hover {
    background: color-mix(in srgb, var(--text) 5%, transparent);
  }
  .label {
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
  .dot {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    flex-shrink: 0;
  }
  .check {
    width: 16px;
    height: 16px;
    flex-shrink: 0;
    fill: none;
    stroke: var(--color-blue);
    stroke-width: 2.4;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .empty,
  .message {
    margin: 0;
    padding: 14px;
    color: var(--color-muted);
    font-size: 13.5px;
  }
</style>
