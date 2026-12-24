<script lang="ts">
import type { GridItem } from "../../calendarView";
import { wholeDue, wholeTime } from "../../hoverCard";

/** All that an event or a task says, on glass: the face of a card that is opened or carried. */
interface Props {
  item: GridItem;
  now: Date;
  calendarName: (calendarId: string) => string;
  /** The width it has at least, in pixels. */
  least: number;
  /** A light crosses it once. */
  lit?: boolean;
}

let { item, now, calendarName, least, lit = false }: Props = $props();

/** As wide as its words need, up to this; a wider card keeps its width. */
const WIDEST = 300;
</script>

<div
  class="face glass"
  class:plain={item.kind === "task"}
  class:high={item.kind === "task" && item.task.priority === 4}
  class:done={item.kind === "task" && item.task.completed}
  class:past={item.kind === "event" && item.event.end <= now}
  class:tentative={item.kind === "event" && item.event.responseStatus !== "accepted"}
>
  {#if lit}<div class="light"></div>{/if}
  <div class="words" style:min-width="{least}px" style:max-width="{Math.max(least, WIDEST)}px">
    {#if item.kind === "event"}
      {@const calendar = calendarName(item.event.calendarId)}
      <span class="title">{item.event.title}</span>
      <span>{wholeTime(item.event)}</span>
      {#if item.event.location}<span>{item.event.location}</span>{/if}
      {#if calendar}<span class="calendar">{calendar}</span>{/if}
    {:else}
      {@const due = wholeDue(item.task)}
      <span class="title"><span class="tickbox"></span>{item.task.content}</span>
      {#if due}<span class="due">{due}</span>{/if}
    {/if}
  </div>
</div>
{#if lit}<div class="rim"></div>{/if}

<style>
  .face {
    position: absolute;
    inset: 0;
    border-radius: inherit;
    overflow: hidden;
  }
  /* Nothing of what is below shows through. */
  .face.glass {
    background-color: var(--card);
  }
  /* The light: a soft band with a bright line in it, once from side to side, under the words. */
  .light {
    --bright: light-dark(rgb(255 255 255 / 0.54), rgb(255 255 255 / 0.34));
    --faint-light: light-dark(rgb(255 255 255 / 0.19), rgb(255 255 255 / 0.12));
    position: absolute;
    inset: 0;
    opacity: 0;
    animation: cross 750ms cubic-bezier(0.35, 0, 0.25, 1) 130ms;
  }
  .light::before {
    content: "";
    position: absolute;
    inset: -30% auto -30% calc(50% - 75px);
    width: 150px;
    transform: skewX(-20deg);
    background: linear-gradient(
      90deg,
      transparent,
      var(--faint-light) 35%,
      var(--bright) 50%,
      var(--faint-light) 62%,
      transparent
    );
  }
  /* The same light where it meets the edge. */
  .rim {
    position: absolute;
    inset: 0;
    padding: 1.5px;
    border-radius: inherit;
    opacity: 0;
    background: linear-gradient(110deg, transparent 42%, white 50%, transparent 58%) 0 0 / 300% 100% no-repeat;
    mask:
      linear-gradient(black 0 0) content-box exclude,
      linear-gradient(black 0 0);
    animation: edge 750ms cubic-bezier(0.35, 0, 0.25, 1) 130ms;
  }
  @keyframes cross {
    from {
      opacity: 1;
      transform: translateX(calc(-50% - 130px));
    }
    to {
      opacity: 1;
      transform: translateX(calc(50% + 130px));
    }
  }
  @keyframes edge {
    from {
      opacity: 1;
      background-position: 100% 0;
    }
    to {
      opacity: 1;
      background-position: 0 0;
    }
  }
  /* Closing (Svelte makes it inert): without the light. */
  :global([inert]) > .rim,
  :global([inert]) > .face > .light {
    display: none;
  }
  @media (prefers-reduced-motion: reduce), (forced-colors: active) {
    .light,
    .rim {
      display: none;
    }
  }
  .words {
    position: relative; /* above the light */
    display: flex;
    flex-direction: column;
    gap: 2px;
    width: max-content;
    box-sizing: border-box;
    padding: 6px 12px 9px 11px;
    font-size: 13px;
    line-height: 18px;
    color: var(--text-soft);
    overflow-wrap: anywhere;
  }
  .title {
    font-size: 14px;
    font-weight: 600;
    color: var(--text);
  }
  :is(.past, .done) .words,
  :is(.past, .done) .title {
    color: var(--muted);
  }
  .calendar {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .calendar::before {
    content: "";
    flex-shrink: 0;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--c);
  }
  .plain .words {
    padding: 4px 12px 8px 5px;
  }
  .plain .title {
    display: flex;
    gap: 8px;
    font-weight: 500;
  }
  .plain .tickbox {
    margin-top: 1px;
  }
  .high .tickbox {
    border-color: var(--glass-alert);
  }
  .done .tickbox {
    border-color: #23874b;
    background: #23874b;
  }
  :global([data-moved]) .tickbox {
    visibility: hidden;
  }
  .due {
    padding-left: 24px;
  }
</style>
