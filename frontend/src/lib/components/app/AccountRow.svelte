<script lang="ts">
import type { Snippet } from "svelte";
import { fitting } from "../../fitting";
import { t } from "../../i18n";
import type { ServiceId, ShowOption } from "../../types";
import ServiceLogo from "./ServiceLogo.svelte";

/**
 * An account in "My calendars". Closed, it names what is shown of it; open, it has a switch for
 * everything.
 */
interface Props {
  service: ServiceId;
  title: string;
  /** Its address, or what sets it apart. */
  of: string;
  /** What it shows now. */
  shown: ShowOption[];
  /** "5 of 7". */
  counted: string;
  /** Said in place of the names. With no switches (`children`) the row does not open. */
  note?: string;
  open: boolean;
  /** Just connected: outlined. */
  fresh: boolean;
  /** Its place in the list: the rows come in one after the other. */
  index: number;
  ontoggle: () => void;
  children?: Snippet;
}

let { service, title, of, shown, counted, note, open, fresh, index, ontoggle, children }: Props = $props();

const GAP = 16;
const REST = 34;
let room = $state(0);
let ruler = $state<HTMLElement>();
let fit = $state(0);

$effect(() => {
  // Read here, so that a new name or color measures again.
  const names = shown.map((o) => o.name);
  const widths = [...(ruler?.children ?? [])]
    .slice(0, names.length)
    .map((e) => (e as HTMLElement).offsetWidth);
  fit = fitting(widths, room, GAP, REST);
});
</script>

<div class="account" class:open class:fresh style:animation-delay={`${index * 60}ms`}>
  {#if children}
    <button class="head" aria-expanded={open} onclick={ontoggle}>{@render head()}</button>
    <div class="fold" inert={!open}>
      <div class="fold-inner"><div class="body">{@render children()}</div></div>
    </div>
  {:else}
    <div class="head">{@render head()}</div>
  {/if}
</div>

{#snippet head()}
  <ServiceLogo {service} size={40} />
  <span class="who">
    <span class="title">{title}</span>
    {#if of}<span class="of" title={of}>{of}</span>{/if}
  </span>
  <span class="names" bind:clientWidth={room}>
    {#if note || !shown.length}
      <span class="note">{note ?? t("Everything is hidden")}</span>
    {:else}
      {#each shown.slice(0, fit) as option (option.key)}{@render named(option)}{/each}
      {#if fit < shown.length}<span class="rest">+{shown.length - fit}</span>{/if}
      <span class="ruler" aria-hidden="true" bind:this={ruler}>
        {#each shown as option (option.key)}{@render named(option)}{/each}
      </span>
    {/if}
  </span>
  <span class="counted">{counted}</span>
  {#if children}
    <svg class="chevron" viewBox="0 0 12 12" aria-hidden="true"><path d="M3 4.5l3 3 3-3" /></svg>
  {/if}
{/snippet}

{#snippet named(option: ShowOption)}
  <span class="name">
    <span class="dot" style:background={option.color ?? "#8e8e93"}></span><span class="cut">{option.name}</span>
  </span>
{/snippet}

<style>
  .account {
    animation: item-in 380ms cubic-bezier(0.2, 0.8, 0.2, 1) both;
  }
  .account + :global(.account) {
    border-top: 1px solid var(--edge);
  }
  .account.fresh {
    box-shadow: inset 0 0 0 1px light-dark(#4aa56b, #2f7d4b);
    border-radius: 16px;
  }
  .head {
    width: 100%;
    min-height: 72px;
    box-sizing: border-box;
    display: grid;
    grid-template-columns: 40px minmax(150px, 230px) minmax(0, 1fr) auto 12px;
    align-items: center;
    column-gap: 16px;
    padding: 10px 18px;
    text-align: left;
    transition: background 140ms ease;
  }
  button.head:hover {
    background: var(--raised);
  }
  button.head:focus-visible {
    outline-offset: -3px;
  }
  .who {
    min-width: 0;
  }
  .title,
  .of {
    display: block;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .title {
    font-weight: 600;
  }
  .of,
  .note,
  .rest,
  .counted {
    font-size: 13px;
    color: var(--text-dim);
  }
  .names {
    position: relative;
    min-width: 0;
    display: flex;
    align-items: center;
    gap: 16px;
    overflow: hidden;
    transition: opacity 220ms ease;
  }
  .open .names {
    opacity: 0;
  }
  .ruler {
    position: absolute;
    visibility: hidden;
    display: flex;
    gap: 16px;
  }
  .ruler .name {
    flex-shrink: 0;
  }
  .name {
    min-width: 0;
    display: inline-flex;
    align-items: center;
    gap: 7px;
    font-size: 13px;
    white-space: nowrap;
    color: var(--text-soft);
    animation: name-in 300ms cubic-bezier(0.2, 0.8, 0.2, 1);
  }
  .cut {
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .dot {
    width: 9px;
    height: 9px;
    flex-shrink: 0;
    border-radius: 50%;
  }
  .rest {
    flex-shrink: 0;
  }
  .counted {
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .chevron {
    width: 12px;
    height: 12px;
    fill: none;
    stroke: var(--text-dim);
    stroke-width: 1.8;
    stroke-linecap: round;
    stroke-linejoin: round;
    transition: transform 260ms ease;
  }
  .open .chevron {
    transform: rotate(180deg);
  }
  .fold {
    display: grid;
    grid-template-rows: 0fr;
    visibility: hidden;
    transition:
      grid-template-rows 320ms cubic-bezier(0.2, 0.8, 0.2, 1),
      visibility 320ms;
  }
  .open .fold {
    grid-template-rows: 1fr;
    visibility: visible;
  }
  .fold-inner {
    min-height: 0;
    overflow: hidden;
  }
  .body {
    padding: 4px 18px 14px 64px;
  }
  @container page (max-width: 760px) {
    .head {
      grid-template-columns: 40px minmax(0, 1fr) auto 12px;
      row-gap: 8px;
    }
    .names {
      grid-area: 2 / 2 / auto / -1;
    }
    .open .names {
      display: none;
    }
  }
  @container page (max-width: 620px) {
    .body {
      padding-left: 18px;
    }
  }
  @keyframes item-in {
    from {
      opacity: 0;
      transform: translateY(10px);
    }
  }
  @keyframes name-in {
    from {
      opacity: 0;
      transform: scale(0.8);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .account,
    .account * {
      animation: none;
      transition: none;
    }
  }
</style>
