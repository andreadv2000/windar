<script lang="ts">
import { t } from "../../i18n";
import type { WindowAction } from "../../types";
import { nativeButton } from "../../windowFrame.svelte";

/** Minimize, maximize and close, flush in the window's top-right corner like Windows' own. */
interface Props {
  maximized: boolean;
  onwindow: (action: WindowAction) => void;
}

let { maximized, onwindow }: Props = $props();
</script>

<div class="wins">
  <button class="win" aria-label={t("Minimize")} onclick={() => onwindow("minimize")}>
    <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5 10h10" /></svg>
  </button>
  <!-- The mouse on it belongs to Windows, for its Snap layouts: the app tells what it does there. -->
  <button
    class="win {nativeButton.state}"
    aria-label={maximized ? t("Restore") : t("Maximize")}
    onclick={() => onwindow("maximize")}
    {@attach nativeButton.follow}
  >
    {#if maximized}
      <svg viewBox="0 0 20 20" aria-hidden="true"
        ><rect x="5" y="7" width="8" height="8" rx="1.5" /><path d="M7.5 5H14a1 1 0 0 1 1 1v6.5" /></svg
      >
    {:else}
      <svg viewBox="0 0 20 20" aria-hidden="true"><rect x="5" y="5" width="10" height="10" rx="1.5" /></svg>
    {/if}
  </button>
  <button
    class="win close"
    aria-label={t("Close")}
    title={t("Close (Windar keeps running in the tray)")}
    onclick={() => onwindow("close")}
  >
    <svg viewBox="0 0 20 20" aria-hidden="true"><path d="m5 5 10 10M15 5 5 15" /></svg>
  </button>
</div>

<style>
  .wins {
    flex-shrink: 0;
    align-self: flex-start;
    display: flex;
    margin-left: 2px;
  }
  .win {
    width: 46px;
    height: 32px;
    display: grid;
    place-items: center;
    border: 0;
    border-radius: 0;
    background: none;
    color: var(--text-soft);
  }
  .win:hover,
  .win.hover {
    background: var(--raised);
  }
  .win.press {
    background: var(--raised-2);
  }
  .win.close:hover {
    background: #c42b1c;
    color: white;
  }
  svg {
    width: 18px;
    height: 18px;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.8;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
</style>
