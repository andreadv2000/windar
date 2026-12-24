<script lang="ts">
import { t } from "../../i18n";

/** What was just done, at the bottom of the window for a few seconds, with Undo. */
interface Props {
  text: string;
  undo: boolean;
  onundo: () => void;
  onclose: () => void;
}

let { text, undo, onundo, onclose }: Props = $props();

const SHOWN_MS = 7000;
let hovered = $state(false);

$effect(() => {
  if (hovered) return;
  const timer = setTimeout(onclose, SHOWN_MS);
  return () => clearTimeout(timer);
});
</script>

<div
  class="toast"
  role="status"
  onpointerenter={() => (hovered = true)}
  onpointerleave={() => (hovered = false)}
>
  <span>{text}</span>
  {#if undo}<button class="undo" title="Ctrl+Z" onclick={onundo}>{t("Undo")}</button>{/if}
  <button class="close" aria-label={t("Dismiss")} onclick={onclose}>
    <svg viewBox="0 0 12 12" aria-hidden="true"><path d="m3 3 6 6M9 3 3 9" /></svg>
  </button>
</div>

<style>
  .toast {
    position: fixed;
    z-index: 55;
    bottom: 22px;
    left: 50%;
    transform: translateX(-50%);
    display: flex;
    align-items: center;
    gap: 14px;
    max-width: min(560px, calc(100vw - 40px));
    min-height: 42px;
    padding: 0 8px 0 18px;
    box-sizing: border-box;
    border: 1px solid var(--edge-2);
    border-radius: 21px;
    background: var(--menu);
    box-shadow: 0 10px 32px light-dark(rgb(0 0 0 / 0.2), rgb(0 0 0 / 0.45));
    font-size: 14px;
    animation: rise 160ms ease-out;
  }
  @keyframes rise {
    from {
      opacity: 0;
      transform: translate(-50%, 8px);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .toast {
      animation: none;
    }
  }
  span {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .undo {
    padding: 4px 6px;
    border: 0;
    background: none;
    color: var(--blue);
    font-weight: 600;
  }
  .undo:hover {
    text-decoration: underline;
  }
  .close {
    display: grid;
    place-items: center;
    width: 28px;
    height: 28px;
    flex-shrink: 0;
    border: 0;
    border-radius: 50%;
    background: none;
  }
  .close:hover {
    background: var(--raised-3);
  }
  svg {
    width: 11px;
    height: 11px;
    stroke: currentColor;
    stroke-width: 1.6;
    stroke-linecap: round;
  }
</style>
