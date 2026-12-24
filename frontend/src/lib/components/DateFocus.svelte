<script lang="ts">
import { cubicOut } from "svelte/easing";
import { prefersReducedMotion } from "svelte/motion";
import type { DayFacts } from "../dayFacts";
import { format, t } from "../i18n";

/**
 * Left part of the widget's top card: the weekday, the big day number, how full the day is, and the ways
 * into the main window. The widget is moved by it. Beside the calendar, or above it in a narrow widget.
 */
interface Props {
  /** The day pointed at in the calendar, else the chosen one. */
  day: Date;
  facts: DayFacts;
  /** The day is only being pointed at. */
  passing: boolean;
  /** The calendar shows one week: there is only room for a small number. */
  folded: boolean;
  onnew: () => void;
  onopenapp: () => void;
}

let { day, facts, passing, folded, onnew, onopenapp }: Props = $props();

const ROLL_PIXELS = 46;

/** 1: to a later day, the numbers move up; -1: to an earlier one. */
let direction = 1;
let before: Date | null = null;
$effect.pre(() => {
  if (before && +before !== +day) direction = day > before ? 1 : -1;
  before = day;
});

function roll(_node: Element, { leaving }: { leaving: boolean }) {
  const far = (leaving ? -direction : direction) * ROLL_PIXELS;
  return {
    duration: prefersReducedMotion.current ? 0 : leaving ? 260 : 380,
    easing: cubicOut,
    css: (shown: number, hidden: number) => `opacity: ${shown}; transform: translateY(${far * hidden}px)`,
  };
}
</script>

<div class="focus" class:folded>
  <div class="words pywebview-drag-region" title={t("Drag to move")}>
    <p class="sr-only" aria-live={passing ? "off" : "polite"}>{format(day, "EEEE, MMMM d")}</p>
    <div class="weekday" aria-hidden="true">{format(day, "EEEE")}</div>
    <div class="big" aria-hidden="true">
      <div class="scale">
        {#key +day}
          <span in:roll={{ leaving: false }} out:roll={{ leaving: true }}>{format(day, "d")}</span>
        {/key}
      </div>
    </div>
    <div class="facts">
      <b>{facts.when}</b>
      <span class="planned">{facts.planned}</span>
      {#if facts.due > 0}<span class="due"><span class="long">{t`${facts.due} due`}</span><span class="short" aria-hidden="true">{facts.due}</span></span>{/if}
    </div>
  </div>
  <div class="acts">
    <button class="new" aria-label={t("New event or task")} title={t("New event or task")} onclick={onnew}>
      <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 3.5v13M3.5 10h13" /></svg>
    </button>
    <button aria-label={t("Open Windar")} title={t("Open Windar")} onclick={onopenapp}>
      <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M8 4H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1v-3M11 4h5v5M16 4l-7 7" /></svg>
    </button>
  </div>
</div>

<style>
  .focus {
    --glide: 340ms cubic-bezier(0.2, 0.8, 0.2, 1);
    display: flex;
    flex-direction: column;
    min-width: 0;
    padding: 4px 0 14px 18px;
  }
  .words {
    flex: 1;
    min-width: 0;
  }
  .weekday {
    height: 24px;
    font-size: 19px;
    font-weight: 700;
    line-height: 24px;
    white-space: nowrap;
    color: var(--accent);
  }
  .big {
    position: relative;
    height: 100px;
    margin-left: -5px;
    overflow: hidden;
    transition: height var(--glide);
  }
  .scale {
    transform-origin: 0 0;
    transition: transform var(--glide);
  }
  .big span {
    position: absolute;
    top: 0;
    left: 0;
    font-family: var(--font-display);
    font-size: 96px;
    font-weight: 200;
    line-height: 100px;
    letter-spacing: -0.03em;
    font-variant-numeric: tabular-nums;
  }
  .folded .big {
    height: 60px;
  }
  .folded .scale {
    transform: scale(0.6);
  }
  .facts {
    display: grid;
    gap: 1px;
    max-height: 66px;
    overflow: hidden;
    font-size: 13px;
    line-height: 20px;
    white-space: nowrap;
    color: var(--muted);
    transition:
      max-height var(--glide),
      opacity 180ms ease;
  }
  .folded .facts {
    max-height: 0;
    opacity: 0;
  }
  .facts b {
    font-weight: 600;
    color: var(--text-soft);
  }
  .planned {
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .due::before {
    content: "";
    display: inline-block;
    width: 9px;
    height: 9px;
    box-sizing: border-box;
    margin-right: 7px;
    border: 1.5px solid var(--red-text);
    border-radius: 2.5px;
  }
  .short {
    display: none;
  }
  .acts {
    display: flex;
    flex-shrink: 0;
    gap: 8px;
    padding-top: 8px;
  }
  button {
    display: grid;
    place-items: center;
    width: 40px;
    height: 40px;
    border: 1px solid transparent;
    border-radius: 50%;
    background: var(--raised);
  }
  button:hover {
    background: var(--raised-2);
  }
  .new {
    border-color: var(--soft-edge);
    background: var(--soft);
    color: var(--soft-text);
  }
  .new:hover {
    background: var(--soft-hover);
  }
  svg {
    width: 17px;
    height: 17px;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.9;
    stroke-linecap: round;
    stroke-linejoin: round;
  }

  /* A narrow widget (its top card is the container): one row above the calendar, as when folded. */
  @container (max-width: 469px) {
    .focus {
      flex-direction: row;
      align-items: center;
      gap: 10px;
      padding: 0 16px 8px 18px;
    }
    .words {
      display: grid;
      grid-template: "big weekday" 24px "big facts" 40px / 72px minmax(0, 1fr);
      column-gap: 6px;
    }
    .weekday {
      grid-area: weekday;
    }
    .big {
      grid-area: big;
      height: 64px;
    }
    .scale {
      transform: scale(0.64);
    }
    .folded .scale {
      transform: scale(0.64);
    }
    .facts,
    .folded .facts {
      grid-area: facts;
      display: flex;
      flex-wrap: wrap;
      gap: 0 10px;
      max-height: 40px;
      opacity: 1;
    }
    /* Only the number: the words would push the hours out of sight. */
    .long {
      position: absolute;
      clip-path: inset(50%);
    }
    .short {
      display: inline;
    }
    .planned {
      order: 1;
      flex-basis: 100%;
    }
    .acts {
      padding-top: 0;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .big,
    .scale,
    .facts {
      transition: none;
    }
  }
</style>
