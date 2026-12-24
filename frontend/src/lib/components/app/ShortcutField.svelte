<script lang="ts">
import { t } from "../../i18n";
import { readKeys } from "../../shortcut";

/** A shortcut, changed by pressing the new one. Empty = none. */
interface Props {
  label: string;
  value: string;
  onchange: (keys: string) => void;
}

let { label, value, onchange }: Props = $props();

let listening = $state(false);
/** Held down so far. */
let held = $state("");

const shown = $derived((listening ? held : value).split("+").filter(Boolean));

function start(): void {
  listening = true;
  held = "";
}

function onkeydown(e: KeyboardEvent): void {
  if (!listening || e.key === "Tab") return;
  e.preventDefault();
  e.stopPropagation();
  if (e.repeat) return;
  if (e.key === "Escape") {
    listening = false;
    return;
  }
  const { keys, complete } = readKeys(e);
  held = keys;
  if (!complete) return;
  listening = false;
  if (keys !== value) onchange(keys);
}
</script>

<div class="shortcut">
  <button
    class="keys"
    class:listening
    aria-label="{label}: {value || t("Off")}"
    aria-pressed={listening}
    onclick={() => (listening ? (listening = false) : start())}
    onblur={() => (listening = false)}
    {onkeydown}
    onkeyup={(e) => listening && (held = readKeys(e).keys)}
  >
    {#each shown as key (key)}<kbd>{t(key)}</kbd>{:else}{listening ? t("Press the keys…") : t("Off")}{/each}
  </button>
  {#if value && !listening}
    <button class="off" aria-label={t("Turn off")} title={t("Turn off")} onclick={() => onchange("")}>
      <svg viewBox="0 0 12 12" aria-hidden="true"><path d="m3 3 6 6M9 3 3 9" /></svg>
    </button>
  {/if}
</div>

<style>
  .shortcut {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  button {
    border: 0;
    background: none;
  }
  .keys {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 5px;
    min-width: 150px;
    height: 38px;
    padding: 0 12px;
    border-radius: 10px;
    background: var(--track);
    color: var(--text-dim);
    font-size: 14px;
  }
  .keys:hover {
    background: var(--raised-2);
  }
  .keys.listening {
    box-shadow: 0 0 0 2px var(--blue);
  }
  kbd {
    padding: 3px 7px;
    border-radius: 6px;
    background: var(--thumb);
    color: var(--text);
    font: inherit;
    font-size: 13px;
  }
  .off {
    display: grid;
    place-items: center;
    width: 30px;
    height: 30px;
    border-radius: 50%;
  }
  .off:hover {
    background: var(--raised-2);
  }
  .off svg {
    width: 12px;
    fill: none;
    stroke: var(--text-dim);
    stroke-width: 1.6;
    stroke-linecap: round;
  }
</style>
