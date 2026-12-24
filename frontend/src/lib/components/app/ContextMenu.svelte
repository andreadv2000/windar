<script lang="ts" module>
export interface MenuItem {
  label: string;
  /** The key that does the same. */
  keys?: string;
  danger?: boolean;
  disabled?: boolean;
  /** A line above it. */
  apart?: boolean;
  action: () => void;
}
</script>

<script lang="ts">
import { t } from "../../i18n";
import { onMount } from "svelte";

/** The right-click menu, at the pointer. Closed by Esc, a click elsewhere or a choice. */
interface Props {
  x: number;
  y: number;
  label: string;
  items: MenuItem[];
  onclose: () => void;
}

let { x, y, label, items, onclose }: Props = $props();

let menu: HTMLElement;
let left = $state(0);
let top = $state(0);

onMount(() => {
  const margin = 8;
  left = Math.max(margin, Math.min(x, window.innerWidth - menu.offsetWidth - margin));
  top = Math.max(margin, Math.min(y, window.innerHeight - menu.offsetHeight - margin));
  const before = document.activeElement;
  menu.querySelector<HTMLButtonElement>("button:not(:disabled)")?.focus();
  return () => before instanceof HTMLElement && before.isConnected && before.focus();
});

function onkeydown(e: KeyboardEvent): void {
  e.stopPropagation();
  if (e.key === "Escape" || e.key === "Tab") {
    e.preventDefault();
    onclose();
    return;
  }
  if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
  e.preventDefault();
  const buttons = [...menu.querySelectorAll<HTMLButtonElement>("button:not(:disabled)")];
  const at = buttons.indexOf(document.activeElement as HTMLButtonElement);
  buttons[(at + (e.key === "ArrowDown" ? 1 : -1) + buttons.length) % buttons.length]?.focus();
}
</script>

<svelte:window onpointerdown={(e) => !menu.contains(e.target as Node) && onclose()} onblur={onclose} onresize={onclose} />

<div
  class="menu"
  role="menu"
  aria-label={label}
  tabindex="-1"
  bind:this={menu}
  style:left="{left}px"
  style:top="{top}px"
  {onkeydown}
  oncontextmenu={(e) => e.preventDefault()}
>
  {#each items as item (item.label)}
    <button
      role="menuitem"
      class:danger={item.danger}
      class:apart={item.apart}
      disabled={item.disabled}
      onclick={() => {
        onclose();
        item.action();
      }}
    >
      {item.label}
      {#if item.keys}<kbd>{item.keys}</kbd>{/if}
    </button>
  {/each}
</div>

<style>
  .menu {
    position: fixed;
    z-index: 60;
    min-width: 210px;
    padding: 5px;
    border: 1px solid var(--edge);
    border-radius: 12px;
    background: var(--menu);
    box-shadow: 0 12px 36px light-dark(rgb(0 0 0 / 0.23), rgb(0 0 0 / 0.5));
    outline: none;
  }
  button {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 24px;
    width: 100%;
    height: 32px;
    padding: 0 10px;
    border: 0;
    border-radius: 7px;
    background: none;
    font-size: 13.5px;
    text-align: left;
  }
  button:hover:not(:disabled),
  button:focus-visible {
    background: var(--raised-2);
    outline: none;
  }
  button:disabled {
    color: var(--off-text);
  }
  .danger {
    color: var(--red-text);
  }
  .apart {
    margin-top: 9px;
    position: relative;
  }
  .apart::before {
    content: "";
    position: absolute;
    left: 6px;
    right: 6px;
    top: -5px;
    border-top: 1px solid var(--edge);
  }
  kbd {
    font: inherit;
    font-size: 12px;
    color: var(--muted);
  }
</style>
