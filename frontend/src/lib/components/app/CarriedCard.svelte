<script lang="ts">
import { onDestroy } from "svelte";
import { type Carry, LAND } from "../../carry.svelte";
import type { Colored } from "../../eventColors";
import { growBox } from "../../hoverCard";
import CardFace from "./CardFace.svelte";

/**
 * The card that is dragged in the Day, Week or Month view: the open card, higher above the grid and trembling a
 * little, with the times it would get. When it is dropped it comes down in its new place.
 */
interface Props {
  carry: Carry;
  now: Date;
  eventColor: (event: Colored) => string;
  calendarName: (calendarId: string) => string;
}

let { carry, now, eventColor, calendarName }: Props = $props();
onDestroy(() => carry.end());

/** From the card, or the open card, to a higher one; it grows when its new times need more room. */
function lift(node: HTMLElement) {
  const { held } = carry;
  if (!held) return;
  const words = node.querySelector(".words") as HTMLElement;
  const grown = () =>
    growBox(
      held.from,
      { width: words.offsetWidth, height: words.offsetHeight },
      { width: window.innerWidth, height: window.innerHeight },
    );
  const put = (box: typeof held.from) => {
    for (const side of ["left", "top", "width", "height"] as const) node.style[side] = `${box[side]}px`;
  };
  put(held.open ? grown() : held.from);
  void node.offsetWidth; // it grows from here
  // Not a transition: the browser skips that at times when the card was already open.
  if (!matchMedia("(prefers-reduced-motion: reduce)").matches)
    node.animate({ "--lift": [held.open ? "4" : "0", "10"] }, { duration: LAND, easing: "ease-out" });
  $effect(() => {
    void carry.item;
    put(carry.landing ?? grown());
  });
}
</script>

{#each carry.held ? [carry.held] : [] as held (held)}
  {@const item = carry.item}
  {#if item}
    <div
      class="carried-card"
      class:landing={carry.landing}
      style:--c={item.kind === "event" ? eventColor(item.event) : `var(--glass-${item.task.priority === 4 && !item.task.completed ? "alert" : "plain"})`}
      style:--time="{LAND}ms"
      style:translate={carry.landing ? "0px 0px" : `${carry.x}px ${carry.y}px`}
      aria-hidden="true"
      data-moved
      use:lift
    >
      <div class="plate">
        <CardFace {item} {now} {calendarName} least={held.from.width} lit={!held.open} />
      </div>
    </div>
  {/if}
{/each}

<style>
  /* How high it is, in pixels. Registered, so that it moves smoothly. */
  @property --lift {
    syntax: "<number>";
    inherits: true;
    initial-value: 0;
  }
  /* This one follows the pointer; the plate in it trembles. */
  .carried-card {
    --lift: 10;
    --ease: var(--time) cubic-bezier(0.2, 0.9, 0.25, 1);
    position: fixed;
    z-index: 50;
    pointer-events: none;
    transition:
      left var(--ease),
      top var(--ease),
      width var(--ease),
      height var(--ease),
      --lift var(--ease);
  }
  .carried-card.landing {
    --lift: 0;
    opacity: 0;
    transition:
      left var(--ease),
      top var(--ease),
      width var(--ease),
      height var(--ease),
      translate var(--ease),
      --lift var(--ease),
      opacity 80ms linear calc(var(--time) - 80ms);
  }
  .plate {
    --side: light-dark(oklch(from var(--c) 0.66 calc(c * 0.8) h), oklch(from var(--c) 0.3 calc(c * 0.6) h));
    --dark: light-dark(rgb(0 0 0 / 0.16), rgb(0 0 0 / 0.35));
    --deep: light-dark(rgb(0 0 0 / 0.24), rgb(0 0 0 / 0.55));
    position: absolute;
    inset: 0;
    border-radius: 13px;
    transform: translateY(calc(var(--lift) * -1px)) scale(calc(1 + var(--lift) * 0.003));
    /* Its thickness, then where it nearly touches, then the shadow of the whole plate. */
    box-shadow:
      0 calc(var(--lift) * 0.1px) 0 var(--side),
      0 calc(var(--lift) * 0.2px) 0 var(--side),
      0 calc(var(--lift) * 0.3px) 0 var(--side),
      0 calc(var(--lift) * 0.4px) 0 var(--side),
      0 calc(var(--lift) * 0.5px) 0 var(--side),
      0 calc(var(--lift) * 1.3px) calc(var(--lift) * 0.8px) var(--dark),
      0 calc(var(--lift) * 3.4px) calc(var(--lift) * 5px) var(--deep);
    animation: tremble 190ms linear infinite;
  }
  .landing .plate {
    animation: none;
  }
  @keyframes tremble {
    25% {
      rotate: 0.7deg;
      translate: 0.5px 0;
    }
    75% {
      rotate: -0.7deg;
      translate: -0.5px 0;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .carried-card,
    .carried-card.landing {
      transition: none;
    }
    .plate {
      animation: none;
    }
  }
</style>
