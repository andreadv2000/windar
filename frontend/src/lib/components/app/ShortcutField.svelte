<script lang="ts">
import { t } from "../../i18n";
import { readKeys, recorder } from "../../shortcut";

/** The keys of a shortcut, changed by pressing the new ones. */
interface Props {
  label: string;
  value: string;
  /** Off: the keys are only remembered. */
  on: boolean;
  /** For Windar's window only: one letter is enough. */
  inWindow: boolean;
  onchange: (keys: string) => void;
}

let { label, value, on, inWindow, onchange }: Props = $props();

let listening = $state(false);
/** Held down so far. */
let held = $state("");

const shown = $derived((listening ? held : value).split("+").filter(Boolean));

$effect(() => {
  if (!listening) return;
  recorder.take = take;
  return () => (recorder.take = null);
});

function start(): void {
  listening = true;
  held = "";
}

function take(keys: string): void {
  listening = false;
  if (keys !== value || !on) onchange(keys);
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
  const { keys, complete } = readKeys(e, inWindow);
  held = keys;
  if (complete) take(keys);
}
</script>

<button
  class="keys"
  class:listening
  class:off={!on && !listening}
  aria-label="{label}: {value.split("+").map((key) => t(key)).join("+")}"
  aria-pressed={listening}
  onclick={() => (listening ? (listening = false) : start())}
  onblur={() => (listening = false)}
  {onkeydown}
  onkeyup={(e) => listening && (held = readKeys(e, inWindow).keys)}
>
  {#each shown as key (key)}<kbd>{t(key)}</kbd>{:else}{t("Press the keys…")}{/each}
</button>

<style>
  .keys {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 5px;
    min-width: 150px;
    height: 38px;
    padding: 0 12px;
    border: 0;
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
  .off kbd {
    color: var(--text-dim);
    text-decoration: line-through;
  }
</style>
