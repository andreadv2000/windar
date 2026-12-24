<script lang="ts" generics="T extends string | number">
import { tick } from "svelte";
import { cubicOut } from "svelte/easing";
import { prefersReducedMotion } from "svelte/motion";
import { fly } from "svelte/transition";
import { t } from "../../i18n";
import { findTyped, type MenuPlace, placeMenu } from "../../selectMenu";

/**
 * One choice of several, in a list that opens from its button. The keyboard stays on the button: arrows,
 * Home, End, Enter, Esc, or the first letters of a name.
 */
interface Props {
  label: string;
  value: T;
  options: { value: T; label: string; color?: string }[];
  /** On the button when there is nothing to choose. */
  empty?: string;
  onpick: (value: T) => void;
}

let { label, value, options, empty = t("None yet"), onpick }: Props = $props();

const TYPING_MS = 700;
const id = $props.id();

let button: HTMLButtonElement;
let menu = $state<HTMLElement>();
let open = $state(false);
/** The option pointed at. */
let at = $state(0);
let place = $state.raw<MenuPlace>({ left: 0, top: 0, maxHeight: 0, above: false });

const chosen = $derived(options.findIndex((o) => o.value === value));
const present = $derived(options[chosen]);

/** In the top layer, so that nothing around the button cuts it off. */
function show(node: HTMLElement): void {
  node.showPopover();
  place = placeMenu(
    button.getBoundingClientRect(),
    { width: node.offsetWidth, height: node.offsetHeight },
    { width: window.innerWidth, height: window.innerHeight },
  );
  tick().then(reveal);
}

function grow(_node: Element, { duration }: { duration: number }) {
  return {
    duration: prefersReducedMotion.current ? 0 : duration,
    easing: cubicOut,
    css: (t: number, u: number) =>
      `opacity: ${t}; transform: translateY(${(place.above ? 10 : -10) * u}px) scale(${1 - 0.06 * u})`,
  };
}

function reveal(): void {
  menu?.querySelectorAll("[role=option]")[at]?.scrollIntoView({ block: "nearest" });
}

function toggle(): void {
  at = Math.max(chosen, 0);
  open = !open;
}

function pick(index: number): void {
  open = false;
  const option = options[index];
  if (option && option.value !== value) onpick(option.value);
}

function goTo(index: number): void {
  if (!open) toggle();
  else at = Math.max(0, Math.min(index, options.length - 1));
  tick().then(reveal);
}

let typed = "";
let typing: ReturnType<typeof setTimeout> | undefined;
$effect(() => () => clearTimeout(typing));

function type(letter: string): void {
  clearTimeout(typing);
  typed += letter;
  typing = setTimeout(() => (typed = ""), TYPING_MS);
  if (!open) toggle();
  const found = findTyped(
    options.map((o) => o.label),
    typed,
    at,
  );
  if (found >= 0) goTo(found);
}

function onkeydown(e: KeyboardEvent): void {
  if (e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.key === "ArrowDown") goTo(at + 1);
  else if (e.key === "ArrowUp") goTo(at - 1);
  else if (e.key === "Home") goTo(0);
  else if (e.key === "End") goTo(options.length - 1);
  else if (e.key === "Escape" && open) open = false;
  else if (e.key === " " && typed) type(e.key);
  else if ((e.key === "Enter" || e.key === " ") && open) pick(at);
  else if (e.key.length === 1 && e.key !== " ") type(e.key);
  else return; // the button opens with Enter and Space by itself
  e.preventDefault();
  e.stopPropagation(); // the page has its own Esc and letters
}

function onscrollcapture(e: Event): void {
  if (open && !menu?.contains(e.target as Node)) open = false;
}
</script>

<svelte:window {onscrollcapture} onresize={() => (open = false)} />

<button
  type="button"
  class="field"
  role="combobox"
  aria-label={label}
  aria-haspopup="listbox"
  aria-expanded={open}
  aria-controls="{id}-list"
  aria-activedescendant={open ? `${id}-${at}` : undefined}
  disabled={options.length === 0}
  bind:this={button}
  onclick={toggle}
  onblur={() => (open = false)}
  {onkeydown}
>
  {#if present?.color}<span class="dot" style:background={present.color}></span>{/if}
  <span class="value">
    {#key value}
      <span in:fly={{ y: 14, duration: prefersReducedMotion.current ? 0 : 280 }}>{present?.label ?? empty}</span>
    {/key}
  </span>
  <svg viewBox="0 0 16 9" aria-hidden="true"><path d="m2 1.5 6 6 6-6" /></svg>
</button>

{#if open}
  <!-- The mouse leaves the keyboard on the button. -->
  <div
    class="menu"
    class:above={place.above}
    id="{id}-list"
    role="listbox"
    aria-label={label}
    tabindex="-1"
    popover="manual"
    bind:this={menu}
    use:show
    in:grow={{ duration: 260 }}
    out:grow={{ duration: 130 }}
    style:left="{place.left}px"
    style:top="{place.top}px"
    style:max-height={place.maxHeight ? `${place.maxHeight}px` : undefined}
    onmousedown={(e) => e.preventDefault()}
  >
    <div class="list">
      <span class="glow" style:translate="0 {at * 100}%"></span>
      {#each options as option, i (option.value)}
        <!-- svelte-ignore a11y_click_events_have_key_events (the button has the keys) -->
        <div
          class="option"
          id="{id}-{i}"
          role="option"
          tabindex="-1"
          aria-selected={i === chosen}
          style:animation-delay="{Math.min(i, 10) * 16}ms"
          onpointermove={() => (at = i)}
          onclick={() => pick(i)}
        >
          {#if option.color}<span class="dot" style:background={option.color}></span>{/if}
          <span class="name">{option.label}</span>
          {#if i === chosen}<svg viewBox="0 0 20 20" aria-hidden="true"><path d="m4 10.5 4 4 8-9" /></svg>{/if}
        </div>
      {/each}
    </div>
  </div>
{/if}

<style>
  .field {
    display: flex;
    align-items: center;
    gap: 10px;
    width: 210px;
    max-width: 100%;
    height: 40px;
    box-sizing: border-box;
    padding: 0 14px 0 16px;
    border-radius: 999px;
    background: var(--raised-2);
    font-size: 14px;
    text-align: left;
    transition: background 160ms ease;
  }
  .field:hover:not(:disabled),
  .field[aria-expanded="true"] {
    background: var(--raised-3);
  }
  .field:disabled {
    opacity: 0.5;
  }
  svg {
    flex-shrink: 0;
    fill: none;
    stroke: currentColor;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .field svg {
    width: 12px;
    height: 8px;
    stroke-width: 2.2;
    color: var(--muted);
    transition: transform 320ms cubic-bezier(0.3, 1.3, 0.5, 1);
  }
  .field[aria-expanded="true"] svg {
    transform: rotate(180deg);
  }
  .value {
    flex: 1;
    min-width: 0;
    display: grid;
    overflow: hidden;
    line-height: 20px;
  }
  .value span {
    grid-area: 1 / 1;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .dot {
    flex-shrink: 0;
    width: 10px;
    height: 10px;
    border-radius: 50%;
    transition: background 260ms ease;
  }
  .menu {
    position: fixed;
    inset: auto;
    margin: 0;
    box-sizing: border-box;
    min-width: 236px;
    max-width: 320px;
    padding: 6px;
    border: 1px solid var(--edge);
    border-radius: 16px;
    background: var(--menu);
    color: var(--text-soft);
    box-shadow: 0 18px 44px light-dark(rgb(0 0 0 / 0.2), rgb(0 0 0 / 0.5));
    font-size: 14px;
    transform-origin: calc(100% - 24px) 0;
    overflow-y: auto;
    outline: none;
  }
  .menu.above {
    transform-origin: calc(100% - 24px) 100%;
  }
  .list {
    position: relative;
  }
  .glow {
    position: absolute;
    inset: 0 0 auto;
    height: 36px;
    border-radius: 10px;
    background: var(--raised-2);
    transition: translate 170ms cubic-bezier(0.2, 0.8, 0.2, 1);
  }
  .option {
    position: relative;
    display: flex;
    align-items: center;
    gap: 11px;
    height: 36px;
    box-sizing: border-box;
    padding: 0 10px 0 12px;
    cursor: pointer;
    outline: none;
    animation: enter 260ms cubic-bezier(0.2, 0.8, 0.2, 1) backwards;
  }
  @keyframes enter {
    from {
      opacity: 0;
      transform: translateY(-8px);
    }
  }
  .option[aria-selected="true"] {
    color: var(--text);
    font-weight: 600;
  }
  .name {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .option svg {
    width: 15px;
    height: 15px;
    stroke-width: 2.6;
    color: var(--red-text);
    stroke-dasharray: 22;
    animation: draw 300ms 120ms ease backwards;
  }
  @keyframes draw {
    from {
      stroke-dashoffset: 22;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .field,
    .field svg,
    .dot,
    .glow {
      transition: none;
    }
    .option,
    .option svg {
      animation: none;
    }
  }
</style>
