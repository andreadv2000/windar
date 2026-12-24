<script lang="ts" generics="T extends string | number">
/** One choice out of a few, side by side; the highlight slides to the chosen one. */
interface Props {
  label: string;
  value: T;
  /** `note`: said more quietly after the label, such as a count. `icon`: the lines of a 24 × 24 drawing
   * before it. */
  options: { value: T; label: string; note?: string; icon?: string }[];
  /** In pixels; it gives way when there is less room. */
  width: number;
  onpick: (value: T) => void;
}

let { label, value, options, width, onpick }: Props = $props();

const at = $derived(options.findIndex((o) => o.value === value));

/** As in any group of radio buttons, the arrows move the choice. */
function onkeydown(e: KeyboardEvent): void {
  const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
  if (!step) return;
  e.preventDefault();
  e.stopPropagation();
  const next = (Math.max(at, 0) + step + options.length) % options.length;
  const group = e.currentTarget as HTMLElement;
  group.querySelectorAll<HTMLElement>("[role='radio']")[next]?.focus();
  onpick(options[next].value);
}
</script>

<div class="group" role="radiogroup" aria-label={label} tabindex="-1" style:width="{width}px" {onkeydown}>
  <div class="rail" aria-hidden="true">
    {#if at >= 0}
      <span class="thumb" style:width="{100 / options.length}%" style:left="{(at * 100) / options.length}%"></span>
    {/if}
  </div>
  {#each options as option, i (option.value)}
    <button
      type="button"
      role="radio"
      aria-checked={i === at}
      tabindex={i === Math.max(at, 0) ? 0 : -1}
      onclick={() => i !== at && onpick(option.value)}
      >{#if option.icon}<svg viewBox="0 0 24 24" aria-hidden="true"><path d={option.icon} /></svg>{/if}{option.label}{#if option.note}<span class="note">{option.note}</span>{/if}</button
    >
  {/each}
</div>

<style>
  .group {
    position: relative;
    display: flex;
    max-width: 100%;
    box-sizing: border-box;
    padding: 3px;
    border-radius: 999px;
    background: var(--rail, var(--track));
  }
  .rail {
    position: absolute;
    inset: 3px;
  }
  .thumb {
    position: absolute;
    top: 0;
    bottom: 0;
    border-radius: 999px;
    background: var(--thumb);
    box-shadow: 0 1px 4px light-dark(rgb(0 0 0 / 0.2), transparent);
    transition: left 320ms cubic-bezier(0.3, 1.25, 0.5, 1);
  }
  button {
    position: relative;
    flex: 1 1 0;
    min-width: 0;
    height: 34px;
    border-radius: 999px;
    font-size: 13px;
    color: var(--text-dim);
    transition: color 200ms ease;
  }
  button:hover,
  button[aria-checked="true"] {
    color: var(--text);
  }
  .note {
    margin-left: 7px;
    color: var(--text-dim);
  }
  svg {
    width: 17px;
    height: 17px;
    margin: -2px 7px 0 0;
    display: inline-block;
    vertical-align: middle;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.8;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  @media (prefers-reduced-motion: reduce) {
    .thumb,
    button {
      transition: none;
    }
  }
</style>
