<script lang="ts">
import type { Snippet } from "svelte";
import { onMount } from "svelte";
import { t } from "../../i18n";

/** A floating card next to `anchor` (left or right of it, whichever fits), closed by Esc or a click outside. */
interface Props {
  anchor: HTMLElement;
  width?: number;
  label: string;
  /** "side": beside the anchor; "above": over it (the sidebar's footer); "below": under it, right-aligned;
   *  "center": under its middle. */
  place?: "side" | "above" | "below" | "center";
  onclose: () => void;
  children: Snippet;
}

let { anchor, width = 340, label, place = "side", onclose, children }: Props = $props();

let card: HTMLElement;
let left = $state(0);
let top = $state(0);
/** Under the anchor there is only this much. */
let room = $state<number | null>(null);

function position(): void {
  const a = anchor.getBoundingClientRect();
  const h = card.offsetHeight;
  const margin = 10;
  if (place === "below" || place === "center") {
    const start = place === "below" ? a.right - width : a.left + a.width / 2 - width / 2;
    left = Math.max(margin, Math.min(start, window.innerWidth - width - margin));
    top = a.bottom + 4;
    room = window.innerHeight - top - margin;
    return;
  }
  if (place === "above") {
    left = Math.max(margin, Math.min(a.left + a.width / 2 - width / 2, window.innerWidth - width - margin));
    top = Math.max(margin, a.top - h - 8);
    return;
  }
  const right = a.right + 10;
  left = right + width <= window.innerWidth - margin ? right : Math.max(margin, a.left - width - 10);
  top = Math.max(margin, Math.min(a.top, window.innerHeight - h - margin));
}

function onpointerdown(e: PointerEvent): void {
  const target = e.target as Node;
  if (!card.contains(target) && !anchor.contains(target)) onclose();
}

function onkeydown(e: KeyboardEvent): void {
  if (e.key === "Escape") {
    e.stopPropagation();
    onclose();
  }
}

onMount(() => {
  position();
  const before = document.activeElement;
  // Opened with the keyboard: go in, and come back afterwards.
  const enter = before === anchor && anchor.matches(":focus-visible");
  if (enter) card.focus();
  const observer = new ResizeObserver(position);
  observer.observe(card);
  return () => {
    observer.disconnect();
    const lost = card.contains(document.activeElement) || document.activeElement === document.body;
    if (enter && lost && anchor.isConnected) anchor.focus();
  };
});
</script>

<svelte:window {onpointerdown} {onkeydown} onresize={position} />

<div class="popover" role="dialog" tabindex="-1" aria-label={label} bind:this={card} style:left="{left}px" style:top="{top}px" style:width="{width}px" style:max-height={room === null ? null : `${room}px`}>
  {@render children()}
</div>

<style>
  .popover {
    position: fixed;
    z-index: 40;
    box-sizing: border-box;
    max-height: calc(100vh - 20px);
    overflow-y: auto;
    border: 1px solid var(--edge);
    border-radius: 16px;
    background: var(--card);
    box-shadow: 0 16px 48px light-dark(rgb(0 0 0 / 0.23), rgb(0 0 0 / 0.5));
    animation: pop 110ms ease-out;
  }
  /* Keeps the scrollbar out of the rounded corners. */
  .popover::-webkit-scrollbar-track {
    margin: 16px 0;
  }
  @keyframes pop {
    from {
      opacity: 0;
      transform: translateY(4px);
    }
  }
</style>
