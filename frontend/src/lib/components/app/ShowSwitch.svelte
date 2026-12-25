<script lang="ts">
import type { ShowOption } from "../../types";

/** Shows or hides one thing: a calendar, a project, a section, a repository. */
interface Props {
  option: ShowOption;
  /** Its name, when it is not to be shown as it came. */
  name?: string;
  /** A section, under its project. */
  child?: boolean;
  disabled?: boolean;
  onclick: () => void;
}

let { option, name = option.name, child = false, disabled = false, onclick }: Props = $props();
</script>

<button class="row" class:child role="switch" aria-checked={option.shown} {disabled} {onclick}>
  {#if option.color && !child}
    <span
      class="dot"
      style:border-color={option.color}
      style:background={option.shown ? option.color : "transparent"}
    ></span>
  {/if}
  <span class="label" title={name}>{name}</span>
  <span class="track"><span class="knob"></span></span>
</button>

<style>
  .row {
    width: 100%;
    min-height: 44px;
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 0 10px;
    border-radius: 10px;
    text-align: left;
    transition: background 140ms ease;
  }
  .row:hover:not(:disabled) {
    background: var(--raised);
  }
  .row:focus-visible {
    outline-offset: -3px;
  }
  .row.child {
    min-height: 38px;
    padding-left: 33px;
    font-size: 14px;
  }
  .row:disabled {
    opacity: 0.45;
  }
  .dot {
    width: 11px;
    height: 11px;
    flex-shrink: 0;
    box-sizing: border-box;
    border: 2px solid;
    border-radius: 50%;
    transition: background 200ms ease;
  }
  .label {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    color: var(--muted);
    transition: color 200ms ease;
  }
  .row[aria-checked="true"] .label {
    color: var(--text);
  }
  .track {
    position: relative;
    width: 44px;
    height: 26px;
    flex-shrink: 0;
    border-radius: 13px;
    background: var(--off);
    transition: background 220ms ease;
  }
  .row[aria-checked="true"] .track {
    background: #2ba84a;
  }
  .knob {
    position: absolute;
    top: 3px;
    left: 3px;
    width: 20px;
    height: 20px;
    border-radius: 50%;
    background: white;
    transition: transform 260ms cubic-bezier(0.3, 1.4, 0.5, 1);
  }
  .row[aria-checked="true"] .knob {
    transform: translateX(18px);
  }
  @media (prefers-reduced-motion: reduce) {
    .row,
    .row * {
      transition: none;
    }
  }
</style>
