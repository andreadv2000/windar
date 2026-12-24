<script lang="ts">
import type { Snippet } from "svelte";
import { prefersReducedMotion } from "svelte/motion";
import { slide } from "svelte/transition";
import { errorText, t } from "../../i18n";
import { changeSettings, DEFAULT_SETTINGS, prefs } from "../../prefs.svelte";
import {
  GLOBAL_SHORTCUTS,
  isGlobal,
  isOn,
  keysOf,
  keysProblem,
  type ShortcutId,
  shortcutChange,
  WINDOW_SHORTCUTS,
} from "../../shortcut";
import type { DataSource, Settings } from "../../types";
import ShortcutField from "./ShortcutField.svelte";

/** A row of Settings that opens into every keyboard shortcut: its keys, and whether it is on. */
interface Props {
  source: DataSource;
  /** The switch of the other settings. */
  onOff: Snippet<[label: string, on: boolean, flip: () => void]>;
}

let { source, onOff }: Props = $props();

let open = $state(false);
/** Beside the shortcut that was being changed. */
let problem = $state<{ id: ShortcutId | null; text: string } | null>(null);

const GROUPS = [
  { title: "From any program", shortcuts: GLOBAL_SHORTCUTS },
  { title: "In the Windar window", shortcuts: WINDOW_SHORTCUTS },
];
const active = $derived([...GLOBAL_SHORTCUTS, ...WINDOW_SHORTCUTS].filter((s) => isOn(s.id)).length);
const changed = $derived(
  Object.keys(prefs.shortcuts).length > 0 ||
    [...prefs.shortcutsOff].sort().join() !== [...DEFAULT_SETTINGS.shortcutsOff].sort().join(),
);

async function save(id: ShortcutId | null, changes: Partial<Settings>): Promise<void> {
  problem = null;
  try {
    await changeSettings(source, changes);
  } catch (err) {
    problem = { id, text: t`Not saved. ${errorText(err)}` };
  }
}

function set(id: ShortcutId, keys: string, on: boolean): void {
  const text = on ? keysProblem(id, keys) : null;
  if (text) problem = { id, text };
  else save(id, shortcutChange(id, keys, on));
}

function reset(): void {
  save(null, { shortcuts: {}, shortcutsOff: [...DEFAULT_SETTINGS.shortcutsOff] });
}
</script>

<button class="head" aria-expanded={open} aria-controls="shortcuts" onclick={() => (open = !open)}>
  <span class="text">
    <span class="name">{t("Keyboard shortcuts")}</span>
    <span class="hint">{t`${active} on`}</span>
  </span>
  <svg class:open viewBox="0 0 12 12" aria-hidden="true"><path d="m2.5 4.5 3.5 3.5 3.5-3.5" /></svg>
</button>
{#if open}
  <div id="shortcuts" class="menu" transition:slide={{ duration: prefersReducedMotion.current ? 0 : 220 }}>
    <p class="hint">{t("Click the keys, then press the new ones")}</p>
    {#each GROUPS as { title, shortcuts } (title)}
      <h3>{t(title)}</h3>
      <ul>
        {#each shortcuts as { id, label } (id)}
          <li>
            <span class="label">{t(label)}</span>
            <ShortcutField
              label={t(label)}
              value={keysOf(id)}
              on={isOn(id)}
              inWindow={!isGlobal(id)}
              onchange={(keys) => set(id, keys, true)}
            />
            {@render onOff(t(label), isOn(id), () => set(id, keysOf(id), !isOn(id)))}
            {#if problem?.id === id}<p class="problem" role="alert">{problem.text}</p>{/if}
          </li>
        {/each}
      </ul>
    {/each}
    {#if problem && !problem.id}<p class="problem" role="alert">{problem.text}</p>{/if}
    <button class="reset" disabled={!changed} onclick={reset}>{t("Usual shortcuts")}</button>
  </div>
{/if}

<style>
  .head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 20px;
    width: 100%;
    min-height: 68px;
    box-sizing: border-box;
    padding: 12px 16px;
    border: 0;
    border-top: 1px solid var(--edge);
    background: none;
    text-align: left;
  }
  .head:hover {
    background: var(--raised-2);
  }
  .head:focus-visible {
    outline-offset: -2px;
  }
  .text {
    display: flex;
    flex-direction: column;
  }
  .name {
    font-weight: 600;
  }
  .hint {
    margin: 0;
    font-size: 13px;
    color: var(--text-dim);
  }
  svg {
    width: 14px;
    margin-right: 14px;
    fill: none;
    stroke: var(--text-dim);
    stroke-width: 1.6;
    stroke-linecap: round;
    stroke-linejoin: round;
    transition: transform 220ms ease;
  }
  svg.open {
    transform: rotate(180deg);
  }
  .menu {
    padding: 0 16px 16px;
  }
  h3 {
    margin: 16px 0 4px;
    font-size: 13px;
    font-weight: 700;
    color: var(--text-dim);
  }
  ul {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0 14px;
    padding: 5px 0;
  }
  .label {
    flex: 1 1 100px;
    min-width: 0;
  }
  .problem {
    flex-basis: 100%;
    box-sizing: border-box;
    margin: 6px 0;
    padding: 7px 12px;
    border-radius: 10px;
    background: var(--error-bg);
    color: var(--error-text);
    font-size: 13px;
  }
  .reset {
    height: 38px;
    margin-top: 14px;
    padding: 0 16px;
    border: 0;
    border-radius: 999px;
    background: var(--raised-2);
    font-size: 14px;
  }
  .reset:hover:enabled {
    background: var(--raised-3);
  }
  .reset:disabled {
    opacity: 0.5;
  }
  @media (prefers-reduced-motion: reduce) {
    svg {
      transition: none;
    }
  }
</style>
