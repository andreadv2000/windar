<script lang="ts">
import type { Sky } from "../../weather";

/** The sky as a small drawing. `sky` null: a pin, for a city still to be chosen. */
interface Props {
  sky: Sky | null;
  size?: number;
}

let { sky, size = 22 }: Props = $props();
</script>

<svg width={size} height={size} viewBox="0 0 24 24" stroke-width={size > 40 ? 1.4 : 1.8} aria-hidden="true">
  {#if sky === null}
    <path d="M12 21s-6.5-5.8-6.5-11a6.5 6.5 0 0 1 13 0c0 5.2-6.5 11-6.5 11Z" /><circle cx="12" cy="10" r="2.3" />
  {:else if sky === "sun"}
    <g class="sun"
      ><circle cx="12" cy="12" r="4.4" /><path
        d="M12 2.6v2M12 19.4v2M2.6 12h2M19.4 12h2M5.4 5.4l1.4 1.4M17.2 17.2l1.4 1.4M5.4 18.6l1.4-1.4M17.2 6.8l1.4-1.4"
      /></g
    >
  {:else if sky === "moon"}
    <path class="cloud" d="M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10Z" />
  {:else if sky === "part" || sky === "part-night"}
    {#if sky === "part"}
      <g class="sun"
        ><circle cx="9" cy="9" r="3.6" /><path d="M9 1.8v1.3M1.8 9h1.3M3.9 3.9l.9.9M14.1 3.9l-.9.9" /></g
      >
    {:else}
      <path class="moon" d="M12.6 9.2A5 5 0 0 1 6.6 3a5 5 0 1 0 6 6.2Z" />
    {/if}
    <path class="cloud" d="M9.5 20h8a3.7 3.7 0 0 0 .4-7.4 5 5 0 0 0-9.6 1.2A3.2 3.2 0 0 0 9.5 20Z" />
  {:else if sky === "cloud"}
    <path class="cloud" d="M7 18.5h10a4.2 4.2 0 0 0 .5-8.4 6 6 0 0 0-11.5 1.4A3.6 3.6 0 0 0 7 18.5Z" />
  {:else}
    <path class="cloud" d="M7 14.5h10a4.2 4.2 0 0 0 .5-8.4A6 6 0 0 0 6 7.5a3.6 3.6 0 0 0 1 7Z" />
    {#if sky === "fog"}
      <path class="mist" d="M5 18h14M8 21h8" />
    {:else if sky === "snow"}
      <path class="snow" d="M8 18.5v.01M12 20.5v.01M16 18.5v.01" />
    {:else if sky === "storm"}
      <path class="bolt" d="m12.8 13-2.6 4.2h3.4L11.4 21.5" />
    {:else}
      <path class="rain" d="M8.5 18l-1 2.5M12.5 18l-1 2.5M16.5 18l-1 2.5" />
    {/if}
  {/if}
</svg>

<style>
  svg {
    flex: none;
    fill: none;
    stroke: currentColor;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .sun,
  .bolt {
    stroke: var(--sun);
  }
  .sun circle {
    fill: var(--sun);
  }
  .cloud,
  .moon {
    fill: var(--cloud);
    stroke: var(--cloud);
  }
  .moon {
    opacity: 0.65;
  }
  .mist {
    stroke: var(--cloud);
  }
  .bolt {
    stroke-width: 2.2;
  }
  .rain {
    stroke: var(--rain);
    stroke-width: 2;
  }
  .snow {
    stroke: var(--snow);
    stroke-width: 2.8;
  }
</style>
