<script lang="ts">
import { t } from "../../i18n";

/** The photo being read: a small version of it with a scanning line, then how it went. */
interface Props {
  preview: string;
  phase: "reading" | "filling" | "done" | "failed";
  /** Why it failed. */
  error?: string | null;
  /** The photo shows other events or tasks too. */
  moreItems: boolean;
  oncancel: () => void;
  onundo: () => void;
  onkey: () => void;
}

let { preview, phase, error = null, moreItems, oncancel, onundo, onkey }: Props = $props();

const title = $derived(
  {
    reading: t("Reading the photo…"),
    filling: t("Filling in…"),
    done: t("Filled in from your photo"),
    failed: error ?? t("Could not read the photo"),
  }[phase],
);
</script>

<div class="scan" class:failed={phase === "failed"}>
  <div class="photo" class:reading={phase === "reading"}>
    <img src={preview} alt="" />
    {#if phase === "reading"}<span class="beam"></span>{/if}
  </div>
  <div class="text" role="status">
    <p class="title">{title}</p>
    {#if phase === "reading"}
      <p>{t("Claude is looking for dates, times and places.")}</p>
    {:else if phase === "done"}
      <p>
        {moreItems ? t("There is more than one in the photo: this is the first. ") : ""}{t("Check it before adding.")}
      </p>
    {/if}
  </div>
  {#if phase === "reading"}
    <button type="button" onclick={oncancel}>{t("Cancel")}</button>
  {:else if phase === "done"}
    <button type="button" onclick={onundo}>{t("Undo")}</button>
  {:else if phase === "failed"}
    <button type="button" onclick={onkey}>{t("API key")}</button>
  {/if}
</div>

<style>
  .scan {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 10px 12px 10px 10px;
    border-radius: 14px;
    background: var(--sheet-card);
    animation: open 220ms ease-out;
  }
  @keyframes open {
    from {
      opacity: 0;
      transform: translateY(-6px);
    }
  }
  .photo {
    position: relative;
    width: 52px;
    height: 64px;
    flex-shrink: 0;
    border-radius: 8px;
    background: var(--sheet);
    overflow: hidden;
    transition: box-shadow 200ms;
  }
  .photo.reading {
    box-shadow: 0 0 0 2px rgb(61 142 245 / 0.7);
  }
  img {
    display: block;
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
  .beam {
    position: absolute;
    inset: 0;
    border-bottom: 2px solid #9cc7ff;
    background: linear-gradient(180deg, transparent 55%, rgb(61 142 245 / 0.55));
    animation: sweep 1.3s ease-in-out infinite alternate;
  }
  @keyframes sweep {
    from {
      transform: translateY(-100%);
    }
    to {
      transform: translateY(0);
    }
  }
  .text {
    flex: 1;
    min-width: 0;
  }
  p {
    margin: 0;
    color: var(--color-muted);
    font-size: 12.5px;
    line-height: 1.35;
  }
  .title {
    margin-bottom: 2px;
    color: var(--text);
    font-size: 13.5px;
    font-weight: 600;
  }
  .failed .title {
    margin: 0;
    color: var(--error);
  }
  button {
    flex-shrink: 0;
    height: 28px;
    padding: 0 12px;
    border-radius: 14px;
    background: var(--sheet-2);
    font-size: 13px;
    font-weight: 600;
  }
  button:hover {
    background: var(--sheet-3);
  }
  @media (prefers-reduced-motion: reduce) {
    .scan,
    .beam {
      animation: none;
    }
  }
</style>
