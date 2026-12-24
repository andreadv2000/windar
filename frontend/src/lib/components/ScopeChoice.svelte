<script lang="ts">
import { errorText, t } from "../i18n";
import type { Scope } from "../types";
import Switch from "./sheet/Switch.svelte";

/** Before a change to a repeating event, or one with guests: which occurrences, and whether to email them. */
interface Props {
  title: string;
  text?: string;
  /** The choices offered; one or none: nothing to choose. */
  scopes?: Scope[];
  /** Offer to email the guests. */
  guests?: boolean;
  /** The calendar service that always emails them, so there is nothing to choose. */
  emailedBy?: string | null;
  /** The confirming button: "Save", "Delete". */
  action: string;
  danger?: boolean;
  onpick: (scope: Scope, notify: boolean) => Promise<void> | void;
  oncancel: () => void;
}

let {
  title,
  text = "",
  scopes = [],
  guests = false,
  emailedBy = null,
  action,
  danger = false,
  onpick,
  oncancel,
}: Props = $props();

const LABELS: Record<Scope, string> = {
  one: t("This event"),
  following: t("This and following events"),
  all: t("All events"),
};

// svelte-ignore state_referenced_locally
let scope = $state<Scope>(scopes[0] ?? "one");
let notify = $state(true);
let busy = $state(false);
let error = $state<string | null>(null);

async function confirm(): Promise<void> {
  if (busy) return;
  busy = true;
  error = null;
  try {
    await onpick(scope, guests && (notify || emailedBy !== null));
  } catch (err) {
    error = errorText(err);
  } finally {
    busy = false;
  }
}

function focusOnMount(node: HTMLButtonElement): void {
  node.focus();
}
</script>

<div class="choice" role="group" aria-label={title}>
  <strong>{title}</strong>
  {#if text}<span class="text">{text}</span>{/if}
  {#if scopes.length > 1}
    <div class="scopes" role="radiogroup" aria-label={t("Which events")}>
      {#each scopes as s (s)}
        <button type="button" role="radio" aria-checked={scope === s} onclick={() => (scope = s)}>
          <span class="ring"></span>{t(LABELS[s])}
        </button>
      {/each}
    </div>
  {/if}
  {#if guests && emailedBy}
    <span class="text">{t`${emailedBy} emails the guests about every change.`}</span>
  {:else if guests}
    <div class="notify"><span>{t("Email the guests")}</span><Switch bind:checked={notify} label={t("Email the guests")} /></div>
  {/if}
  {#if error}<p class="error" role="alert">{error}</p>{/if}
  <div class="buttons">
    <button type="button" class="secondary" disabled={busy} onclick={oncancel}>{t("Cancel")}</button>
    <button type="button" class="primary" class:danger disabled={busy} onclick={confirm} use:focusOnMount>
      {busy ? t("One moment…") : action}
    </button>
  </div>
</div>

<style>
  .choice {
    display: flex;
    flex-direction: column;
    gap: 10px;
    font-size: 14px;
    color: var(--text-soft);
  }
  strong {
    font-size: 15px;
    color: var(--text);
    overflow-wrap: anywhere;
  }
  .text {
    font-size: 13px;
  }
  .scopes {
    display: flex;
    flex-direction: column;
    border-radius: 12px;
    background: color-mix(in srgb, var(--text) 7%, transparent);
    overflow: hidden;
  }
  .scopes button {
    display: flex;
    align-items: center;
    gap: 10px;
    min-height: 40px;
    padding: 0 12px;
    border: 0;
    background: none;
    text-align: left;
    font-size: 14px;
  }
  .scopes button + button {
    border-top: 1px solid color-mix(in srgb, var(--text) 7%, transparent);
  }
  .scopes button:hover {
    background: color-mix(in srgb, var(--text) 5%, transparent);
  }
  .ring {
    width: 16px;
    height: 16px;
    flex-shrink: 0;
    box-sizing: border-box;
    border: 2px solid var(--faint);
    border-radius: 50%;
  }
  [aria-checked="true"] .ring {
    border: 5px solid var(--blue);
  }
  .notify {
    display: flex;
    align-items: center;
    justify-content: space-between;
    min-height: 34px;
  }
  .buttons {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
  }
  .buttons button {
    height: 36px;
    border: 0;
    border-radius: 10px;
    font-size: 13.5px;
    font-weight: 600;
  }
  .secondary {
    background: color-mix(in srgb, var(--text) 12%, transparent);
  }
  .primary {
    background: var(--blue);
    color: var(--on-accent);
  }
  .primary.danger {
    background: #ff453a;
  }
  .buttons button:hover {
    filter: brightness(1.12);
  }
  button:disabled {
    opacity: 0.6;
  }
  .error {
    margin: 0;
    font-size: 13px;
    color: var(--error);
  }
</style>
