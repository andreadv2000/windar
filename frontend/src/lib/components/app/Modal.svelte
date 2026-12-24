<script lang="ts">
import type { Snippet } from "svelte";
import { t } from "../../i18n";

/** A dialog over the main window: the card is the child, the dimmed backdrop closes it. */
interface Props {
  width: number;
  /** Left out: as tall as its content. */
  height?: number;
  label: string;
  onclose: () => void;
  children: Snippet;
}

let { width, height, label, onclose, children }: Props = $props();

function onkeydown(e: KeyboardEvent): void {
  if (e.key === "Escape") {
    e.stopPropagation();
    onclose();
  }
}
</script>

<svelte:window {onkeydown} />

<div class="backdrop" role="presentation" onpointerdown={(e) => e.target === e.currentTarget && onclose()}>
  <div
    class="slot"
    role="dialog"
    aria-modal="true"
    aria-label={label}
    style:width="{width}px"
    style:height={height ? `min(${height}px, calc(100vh - 48px))` : "auto"}
    style:max-height="calc(100vh - 48px)"
  >
    {@render children()}
  </div>
</div>

<style>
  .backdrop {
    position: fixed;
    inset: 0;
    z-index: 50;
    display: grid;
    place-items: center;
    background: light-dark(rgb(0 0 0 / 0.2), rgb(0 0 0 / 0.45));
    animation: fade 120ms ease-out;
  }
  .slot {
    position: relative;
    border-radius: 28px;
    box-shadow: 0 18px 60px light-dark(rgb(0 0 0 / 0.25), rgb(0 0 0 / 0.55));
  }
  @keyframes fade {
    from {
      opacity: 0;
    }
  }
</style>
