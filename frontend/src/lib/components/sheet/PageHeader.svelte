<script lang="ts">
import { t } from "../../i18n";

/** The title of a page inside the item form, with its back button. */
interface Props {
  title: string;
  onback: () => void;
}

let { title, onback }: Props = $props();
</script>

<header>
  <button type="button" class="back" aria-label={t("Back")} onclick={onback}>
    <svg viewBox="0 0 12 20" aria-hidden="true"><path d="M10 2 2 10l8 8" /></svg>
  </button>
  <h3>{title}</h3>
</header>

<style>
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
</style>
