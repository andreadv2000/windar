<script lang="ts">
import { EVENT_COLORS } from "../../eventColors";
import { t } from "../../i18n";

/** The color of one event: its calendar's, or one of its own. */
interface Props {
  /** "" = the calendar's. */
  value: string;
  calendarColor: string;
  onpick: (id: string) => void;
}

let { value, calendarColor, onpick }: Props = $props();
const choices = $derived([{ id: "", name: "Calendar color", hex: calendarColor }, ...EVENT_COLORS]);
</script>

<div class="colors" role="radiogroup" aria-label={t("Color")}>
  {#each choices as c (c.id)}
    <button
      type="button"
      role="radio"
      aria-checked={value === c.id}
      aria-label={t(c.name)}
      title={t(c.name)}
      style:--c={c.hex}
      onclick={() => onpick(c.id)}
    ></button>
  {/each}
</div>

<style>
  .colors {
    display: flex;
    justify-content: space-between;
    padding: 12px 14px;
  }
  button {
    width: 20px;
    height: 20px;
    border-radius: 50%;
    background: var(--c);
  }
  /* The calendar's own stands apart. */
  button:first-child {
    border-radius: 6px;
  }
  button[aria-checked="true"] {
    outline: 2px solid var(--c);
    outline-offset: 2px;
  }
</style>
