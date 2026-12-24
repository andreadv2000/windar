<script lang="ts">
import { t } from "../../i18n";

/** A field that collects several words or addresses as chips: guests, labels. Enter or a comma adds one. */
interface Props {
  values: string[];
  placeholder: string;
  label: string;
  /** Offered while typing. */
  suggestions?: string[];
  /** Why a text cannot be added, or null. */
  check?: (text: string) => string | null;
  /** Text typed but not added yet, so that saving can take it too. */
  typed?: string;
  onchange: (values: string[]) => void;
}

let {
  values,
  placeholder,
  label,
  suggestions = [],
  check = () => null,
  typed = $bindable(""),
  onchange,
}: Props = $props();

let problem = $state<string | null>(null);
const has = (text: string) => values.some((v) => v.toLowerCase() === text.toLowerCase());
const offered = $derived(
  suggestions.filter((s) => !has(s) && s.toLowerCase().includes(typed.trim().toLowerCase())).slice(0, 6),
);

function add(text: string): void {
  // Several at once, as when pasted from an email.
  const added = [...values];
  const left: string[] = [];
  for (const part of text
    .split(/[,;\n]+/)
    .map((p) => p.trim())
    .filter(Boolean)) {
    const why = check(part);
    if (why) {
      problem = why;
      left.push(part);
    } else if (!added.some((v) => v.toLowerCase() === part.toLowerCase())) added.push(part);
  }
  if (!left.length) problem = null;
  typed = left.join(", ");
  if (added.length !== values.length) onchange(added);
}

function onkeydown(e: KeyboardEvent): void {
  if (e.key === "Enter" || e.key === "," || e.key === ";") {
    if (e.key === "Enter" && !typed.trim()) return;
    e.preventDefault();
    add(typed);
  } else if (e.key === "Backspace" && !typed && values.length) onchange(values.slice(0, -1));
}
</script>

<div class="field">
  <div class="line">
    {#each values as value (value)}
      <span class="chip">
        <span class="name">{value}</span>
        <button type="button" aria-label={t`Remove ${value}`} onclick={() => onchange(values.filter((v) => v !== value))}>
          <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M6 6l8 8M14 6l-8 8" /></svg>
        </button>
      </span>
    {/each}
    <input
      {placeholder}
      aria-label={label}
      bind:value={typed}
      oninput={() => (problem = null)}
      {onkeydown}
      onblur={() => typed.trim() && add(typed)}
    />
  </div>
  {#if problem}<p role="alert">{problem}</p>{/if}
  {#if offered.length && (typed.trim() || !values.length)}
    <div class="offered">
      {#each offered as s (s)}
        <!-- Before the field loses focus, which would add what is typed so far. -->
        <button
          type="button"
          onpointerdown={(e) => e.preventDefault()}
          onclick={() => {
            typed = "";
            onchange([...values, s]);
          }}>{s}</button
        >
      {/each}
    </div>
  {/if}
</div>

<style>
  .field {
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 6px 14px;
  }
  .line,
  .offered {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .chip {
    display: inline-flex;
    align-items: center;
    gap: 2px;
    max-width: 100%;
    height: 28px;
    padding: 0 4px 0 10px;
    box-sizing: border-box;
    border-radius: 14px;
    background: var(--sheet-2);
    font-size: 13px;
  }
  .name {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .chip button {
    display: grid;
    place-items: center;
    width: 20px;
    height: 20px;
    flex-shrink: 0;
    border-radius: 50%;
  }
  .chip button:hover {
    background: color-mix(in srgb, var(--text) 12%, transparent);
  }
  svg {
    width: 11px;
    height: 11px;
    stroke: var(--text);
    stroke-width: 2;
    stroke-linecap: round;
  }
  input {
    flex: 1;
    min-width: 120px;
    height: 30px;
    padding: 0;
    border: 0;
    background: transparent;
    color: var(--text);
    font: inherit;
    font-size: 14px;
    outline: none;
    user-select: text;
  }
  input::placeholder {
    color: var(--off-text);
  }
  p {
    margin: 0;
    font-size: 12.5px;
    color: var(--error);
  }
  .offered button {
    height: 26px;
    padding: 0 10px;
    border-radius: 13px;
    border: 1px solid var(--edge-2);
    color: var(--text-soft);
    font-size: 12.5px;
  }
  .offered button:hover {
    background: var(--sheet-2);
  }
</style>
