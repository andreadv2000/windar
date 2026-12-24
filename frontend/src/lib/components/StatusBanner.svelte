<script lang="ts">
import { timeText } from "../dates";
import { count, format, message, t } from "../i18n";
import type { SourceStatus } from "../types";

/**
 * A thin line when data could not be refreshed, changes made offline wait to be sent, or some could not be
 * saved in the end. Connecting accounts is done in "My calendars".
 */
interface Props {
  status: SourceStatus;
  /** The user has read the problems. */
  onclear?: () => void;
}

let { status, onclear }: Props = $props();

const visible = $derived(status.offline || status.message !== null || status.pending > 0);
const waiting = $derived(status.pending ? t`${count(status.pending, "change")} waiting to be sent` : "");
const line = $derived(
  [status.offline ? t("Offline") : (status.message ?? "").split("; ").map(message).join("; "), waiting]
    .filter(Boolean)
    .join(" · "),
);
</script>

{#if visible}
  <section class="card banner" data-shape aria-label={t("Sync status")} role="status">
    {line}
    {#if status.updatedAt}{t`· updated ${format(status.updatedAt, "MMM d")}, ${timeText(status.updatedAt)}`}{/if}
  </section>
{/if}
{#if status.problems.length}
  <section class="card banner problems" data-shape aria-label={t("Changes that were not saved")} role="alert">
    <div>
      <strong>{t("Not saved after all:")}</strong>
      <ul>
        {#each status.problems as problem, i (i)}<li>{message(problem)}</li>{/each}
      </ul>
    </div>
    {#if onclear}<button onclick={onclear}>{t("OK")}</button>{/if}
  </section>
{/if}

<style>
  .banner {
    padding: 9px 16px;
    border-radius: 16px;
    font-size: 13px;
    color: var(--color-muted);
  }
  .problems {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
    background: var(--error-bg);
    color: var(--error-text);
  }
  * + .problems {
    margin-top: 6px;
  }
  ul {
    margin: 4px 0 0;
    padding-left: 18px;
  }
  button {
    padding: 4px 14px;
    border: 0;
    border-radius: 10px;
    background: color-mix(in srgb, var(--text) 14%, transparent);
    font-weight: 600;
  }
</style>
