<script lang="ts">
import { t } from "../../i18n";
import type { WindowAction } from "../../types";
import WindowButtons from "./WindowButtons.svelte";

/** The title bar of a page that takes the calendar's place: a way back, the title, the window buttons. */
interface Props {
  title: string;
  /** Name of the page Back goes to. */
  back: string;
  maximized: boolean;
  native: boolean;
  onback: () => void;
  onwindow: (action: WindowAction) => void;
}

let { title, back, maximized, native, onback, onwindow }: Props = $props();
</script>

<header class:native>
  <button class="back" title={t`Back to ${back} (Esc)`} onclick={onback}>
    <svg viewBox="0 0 12 20" aria-hidden="true"><path d="M9 3 3 10l6 7" /></svg>{back}
  </button>
  <div class="drag titlebar">
    <h1>{title}</h1>
  </div>
  {#if native}<WindowButtons {maximized} {onwindow} />{/if}
</header>

<style>
  header {
    display: flex;
    align-items: center;
    gap: 14px;
    height: 72px;
    flex-shrink: 0;
    box-sizing: border-box;
    padding: 0 14px 0 18px;
    border-bottom: 1px solid var(--line);
  }
  header.native {
    padding-right: 0;
  }
  .back {
    flex-shrink: 0;
    display: flex;
    align-items: center;
    gap: 9px;
    height: 40px;
    padding: 0 16px 0 13px;
    border-radius: 999px;
    background: var(--raised);
    transition: background 140ms ease;
  }
  .back:hover {
    background: var(--raised-2);
  }
  svg {
    width: 9px;
    height: 15px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2.2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .drag {
    flex: 1;
    min-width: 0;
    align-self: stretch;
    display: flex;
    align-items: center;
  }
  h1 {
    margin: 0;
    font-size: 22px;
    font-weight: 700;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
</style>
