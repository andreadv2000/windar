<script lang="ts">
import { t } from "../i18n";

/** Bottom-right grip: drag it to change the widget window's size. */
interface Props {
  /** The window's new size in logical pixels. */
  resize: (width: number, height: number) => Promise<void>;
}

let { resize }: Props = $props();

let start: { x: number; y: number; width: number; height: number } | null = null;
let wanted: [number, number] | null = null;
let sending = false;

/** One resize in flight at a time; only the latest wanted size is sent next. */
async function flush(): Promise<void> {
  if (sending || !wanted) return;
  sending = true;
  const [width, height] = wanted;
  wanted = null;
  try {
    await resize(width, height);
  } catch (err) {
    console.warn("resize failed", err);
  } finally {
    sending = false;
  }
  await flush();
}

function onpointerdown(e: PointerEvent): void {
  if (e.button !== 0) return;
  e.preventDefault();
  (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
  // Screen coordinates: they do not move with the window while it grows.
  start = { x: e.screenX, y: e.screenY, width: window.innerWidth, height: window.innerHeight };
}

function onpointermove(e: PointerEvent): void {
  if (!start) return;
  wanted = [Math.round(start.width + e.screenX - start.x), Math.round(start.height + e.screenY - start.y)];
  flush();
}

function onpointerup(): void {
  start = null;
}
</script>

<div
  class="grip"
  role="separator"
  aria-label={t("Drag to resize the widget")}
  title={t("Drag to resize")}
  {onpointerdown}
  {onpointermove}
  {onpointerup}
  onpointercancel={onpointerup}
>
  <svg viewBox="0 0 12 12" aria-hidden="true"><path d="M11 3 3 11M11 7l-4 4" /></svg>
</div>

<style>
  .grip {
    position: absolute;
    right: 4px;
    bottom: 4px;
    z-index: 3;
    display: grid;
    place-items: center;
    width: 16px;
    height: 16px;
    cursor: nwse-resize;
    touch-action: none;
    color: var(--color-dim);
  }
  .grip:hover {
    color: var(--color-muted);
  }
  svg {
    width: 12px;
    height: 12px;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.6;
    stroke-linecap: round;
  }
</style>
