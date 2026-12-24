<script lang="ts">
import { onMount } from "svelte";
import { t } from "../../i18n";
import type { PhotoSource } from "../../types";

/** A page of the sheet: the Claude API key that reading photos needs. */
interface Props {
  photos: PhotoSource;
  onopenkeys: () => Promise<void>;
  /** A key was accepted. */
  onconnected: () => void;
  onback: () => void;
}

let { photos, onopenkeys, onconnected, onback }: Props = $props();

let key = $state("");
let busy = $state(false);
let error = $state<string | null>(null);
let saved = $state(false);

onMount(() => {
  photos.connected().then(
    (connected) => (saved = connected),
    () => {}, // only hides the remove button
  );
});

async function attempt(action: () => Promise<void>): Promise<void> {
  busy = true;
  error = null;
  try {
    await action();
  } catch (err) {
    error = err instanceof Error ? err.message : String(err);
  } finally {
    busy = false;
  }
}

function connect(e: SubmitEvent): void {
  e.preventDefault();
  if (busy || !key.trim()) return;
  attempt(async () => {
    await photos.connect(key);
    key = "";
    onconnected();
  });
}

const remove = () =>
  attempt(async () => {
    await photos.disconnect();
    saved = false;
  });
</script>

<div class="page">
  <header>
    <button type="button" class="back" aria-label={t("Back")} onclick={onback}>
      <svg viewBox="0 0 12 20" aria-hidden="true"><path d="M10 2 2 10l8 8" /></svg>
    </button>
    <h3>{t("Fill in from a photo")}</h3>
  </header>

  <p>
    {t("Claude reads a poster, ticket, screenshot or note and fills in the form. You check it before anything is added.")}
  </p>
  <ul>
    <li>{t("You need an API key from Claude Console. It is paid by use, usually a few cents a photo, and is separate from a claude.ai plan.")}</li>
    <li>{t("Each photo you choose is sent to Anthropic, without its GPS position and other hidden details. Anthropic keeps it for up to 30 days.")}</li>
    <li>{t("The key is kept in Windows Credential Manager.")}</li>
  </ul>

  <button type="button" class="secondary" disabled={busy} onclick={() => attempt(onopenkeys)}>
    {t("Get a key in Claude Console")}
  </button>

  <form onsubmit={connect}>
    <input
      type="password"
      placeholder={saved ? t("Paste a new API key") : t("Paste your API key")}
      aria-label={t("Claude API key")}
      autocomplete="off"
      bind:value={key}
    />
    <button type="submit" class="primary" disabled={busy || !key.trim()}>{busy ? t("Checking…") : t("Connect")}</button>
  </form>

  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if saved}
    <button type="button" class="remove" disabled={busy} onclick={remove}>{t("Remove the saved key")}</button>
  {/if}
</div>

<style>
  .page {
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  header {
    display: flex;
    align-items: center;
    gap: 10px;
    height: 34px;
  }
  h3 {
    margin: 0;
    font-size: 17px;
    font-weight: 700;
  }
  .back {
    display: grid;
    place-items: center;
    width: 32px;
    height: 32px;
    border-radius: 50%;
    background: var(--sheet-card);
  }
  .back svg {
    width: 8px;
    height: 14px;
    fill: none;
    stroke: var(--text);
    stroke-width: 2.6;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  p {
    margin: 0;
    font-size: 14px;
    line-height: 1.45;
  }
  ul {
    display: flex;
    flex-direction: column;
    gap: 8px;
    margin: 0;
    padding: 12px 14px 12px 30px;
    border-radius: 14px;
    background: var(--sheet-card);
    color: var(--text-soft);
    font-size: 13px;
    line-height: 1.4;
    list-style: disc;
  }
  form {
    display: flex;
    gap: 8px;
  }
  input {
    flex: 1;
    min-width: 0;
    height: 36px;
    box-sizing: border-box;
    padding: 0 14px;
    border: 0;
    border-radius: 10px;
    background: var(--sheet-card);
    color: var(--text);
    font: inherit;
    font-size: 14px;
    user-select: text;
  }
  input::placeholder {
    color: var(--faint);
  }
  .primary,
  .secondary {
    height: 36px;
    padding: 0 16px;
    border-radius: 18px;
    font-size: 14px;
    font-weight: 600;
  }
  .primary {
    background: var(--color-blue);
    color: var(--on-accent);
  }
  .secondary {
    background: var(--sheet-2);
  }
  .secondary:hover {
    background: var(--sheet-3);
  }
  button:disabled {
    background: var(--sheet-card);
    color: var(--off-text);
  }
  .remove {
    align-self: flex-start;
    padding: 4px 0;
    background: none;
    color: var(--error);
    font-size: 13px;
  }
  .remove:disabled {
    background: none;
  }
  .error {
    color: var(--error);
    font-size: 13px;
  }
</style>
