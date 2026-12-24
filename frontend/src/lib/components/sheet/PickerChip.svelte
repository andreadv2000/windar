<script lang="ts">
import type { Snippet } from "svelte";

/** A rounded chip showing a date or time; clicking it opens or closes its picker under the row. */
interface Props {
  label: string;
  ariaLabel: string;
  /** Its picker is open. */
  active: boolean;
  ontoggle: () => void;
  icon?: Snippet;
}

let { label, ariaLabel, active, ontoggle, icon }: Props = $props();
</script>

<button
  type="button"
  class="chip"
  class:active
  aria-label={`${ariaLabel}: ${label}`}
  aria-expanded={active}
  onclick={ontoggle}
>
  {@render icon?.()}
  {label}
</button>

<style>
  .chip {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    height: 30px;
    padding: 0 12px;
    border-radius: 8px;
    background: var(--sheet-2);
    font-size: 14px;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .chip:hover {
    background: var(--sheet-3);
  }
  .chip.active {
    color: var(--color-blue);
  }
</style>
