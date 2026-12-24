<script lang="ts">
/** The Windar icon in the colors of the current theme (same shapes as the files in `src/wincal/icons`). */
interface Props {
  size?: number;
}

let { size = 26 }: Props = $props();
</script>

<svg width={size} height={size} viewBox="0 0 100 100" aria-hidden="true">
  <rect class="edge" width="100" height="100" rx="23" />
  <rect class="tile" x="1.5" y="1.5" width="97" height="97" rx="21.5" />
  <path class="fold" d="M35 71L50 38L65 71" />
  <path class="side" d="M19 30L35 71M65 71L81 30" />
</svg>

<style>
  .edge {
    fill: light-dark(#d9d9d9, #3a3a3a);
  }
  .tile {
    fill: light-dark(#ffffff, #1f1f1f);
  }
  path {
    fill: none;
    stroke-width: 13;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .fold {
    stroke: light-dark(#ff9e97, #a3261f);
  }
  .side {
    stroke: #ff3b30;
  }
</style>
