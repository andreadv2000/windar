<script lang="ts">
import { onDestroy, untrack } from "svelte";
import { cubicOut } from "svelte/easing";
import type { Colored } from "../../eventColors";
import { type Box, growBox } from "../../hoverCard";
import type { HoverCards, OpenCard } from "../../hoverCard.svelte";
import type { CalendarEvent, Task } from "../../types";
import CardFace from "./CardFace.svelte";

/**
 * A card of the Day, Week or Month view, opened over itself to show all it says. It is a copy that the
 * pointer goes through: clicks, drags and the tick box stay with the real card below it.
 *
 * It rises like a plate of glass, with a thickness and a shadow, and a light crosses it once.
 */
interface Props {
  cards: HoverCards;
  events: CalendarEvent[];
  tasks: Task[];
  now: Date;
  eventColor: (event: Colored) => string;
  calendarName: (calendarId: string) => string;
}

let { cards, events, tasks, now, eventColor, calendarName }: Props = $props();

// The real card may have moved or gone.
$effect(() => {
  void events;
  void tasks;
  untrack(cards.close);
});
onDestroy(() => cards.close());

/** From the card's box to the open one, rising, and back. */
function grow(node: HTMLElement, { from }: OpenCard) {
  const words = node.querySelector(".words") as HTMLElement;
  const to = growBox(
    from,
    { width: words.offsetWidth, height: words.offsetHeight },
    { width: window.innerWidth, height: window.innerHeight },
  );
  for (const side of ["left", "top", "width", "height"] as const) node.style[side] = `${to[side]}px`;
  // Away from the real tick box it would be one that does nothing.
  node.toggleAttribute("data-moved", to.left !== from.left || to.top !== from.top);
  const at = (side: keyof Box, k: number) => `${side}: ${from[side] + (to[side] - from[side]) * k}px;`;
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  return (options?: { direction: "in" | "out" }) => ({
    duration: still || cards.taken ? 0 : options?.direction === "out" ? 180 : 260,
    easing: cubicOut,
    css: (k: number) =>
      `${at("left", k)}${at("top", k)}${at("width", k)}${at("height", k)}--rise: ${k};opacity: ${Math.min(1, k * 3)};`,
  });
}
</script>

<svelte:window
  onpointerdowncapture={(e) => e.button !== 0 && cards.close()}
  onpointerupcapture={cards.close}
  onkeydowncapture={cards.close}
  onscrollcapture={cards.close}
  onresize={cards.close}
  onblur={cards.close}
/>

{#each cards.open ? [cards.open] : [] as card (card)}
  {@const { item, from } = card}
  <div
    class="hover-card"
    style:--c={item.kind === "event" ? eventColor(item.event) : `var(--glass-${item.task.priority === 4 && !item.task.completed ? "alert" : "plain"})`}
    aria-hidden="true"
    transition:grow={card}
  >
    <CardFace {item} {now} {calendarName} least={from.width} lit />
  </div>
{/each}

<style>
  /* How far it has risen, 0 to 1. Registered, so that it moves smoothly. */
  @property --rise {
    syntax: "<number>";
    inherits: false;
    initial-value: 1;
  }
  .hover-card {
    --side: light-dark(oklch(from var(--c) 0.66 calc(c * 0.8) h), oklch(from var(--c) 0.3 calc(c * 0.6) h));
    --dark: light-dark(rgb(0 0 0 / 0.16), rgb(0 0 0 / 0.35));
    --deep: light-dark(rgb(0 0 0 / 0.22), rgb(0 0 0 / 0.5));
    position: fixed;
    z-index: 30; /* below the popovers */
    box-sizing: border-box;
    border-radius: 13px;
    pointer-events: none;
    transform: translateY(calc(var(--rise) * -4px));
    /* Its thickness, then where it nearly touches, then the shadow of the whole plate. */
    box-shadow:
      0 calc(var(--rise) * 1px) 0 var(--side),
      0 calc(var(--rise) * 2px) 0 var(--side),
      0 calc(var(--rise) * 3px) 0 var(--side),
      0 calc(var(--rise) * 5px) calc(var(--rise) * 3px) var(--dark),
      0 calc(var(--rise) * 17px) calc(var(--rise) * 28px) var(--deep);
  }
</style>
