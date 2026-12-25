<script lang="ts">
import { untrack } from "svelte";
import type { AppState } from "../../appState.svelte";
import { count, errorText, t } from "../../i18n";
import { changeSettings, prefs } from "../../prefs.svelte";
import { connectedServices, countItems, type MenuLists, menuLists, updatedText } from "../../sideMenu";
import { themeOptions } from "../../themeOptions";
import type { Settings, ShowOption } from "../../types";
import Segmented from "./Segmented.svelte";

/**
 * The menu that slides over the sidebar, opened by the icon next to Windar's name: every calendar with a
 * switch, the theme, the other pages, and how fresh the data is.
 */
interface Props {
  open: boolean;
  /** Opened with a key: the first item takes the focus, with its outline. */
  byKey: boolean;
  app: AppState;
  now: Date;
  onclose: () => void;
  oncalendars: () => void;
  onsettings: () => void;
  onprint: () => void;
  onexport: () => void;
}

let { open, byKey, app, now, onclose, oncalendars, onsettings, onprint, onexport }: Props = $props();

let nav: HTMLElement;
let lists = $state<MenuLists | null>(null);
let services = $state(0);
/** Changes being saved: what is on screen is newer than any answer. */
let saving = 0;
let refreshing = $state(false);
let turns = $state(0);

const all = $derived(lists ? [...lists.calendars, ...lists.projects, ...lists.repositories] : []);
const shown = $derived(all.filter((o) => o.shown).length);
const counts = $derived(open ? countItems(app.events, app.tasks, app.range) : new Map<string, number>());

async function refreshLists(): Promise<void> {
  try {
    const [status, options] = await Promise.all([
      app.accounts.connectionStatus(),
      app.accounts.showOptions(),
    ]);
    services = connectedServices(status);
    if (saving === 0) lists = menuLists(options, lists, app.status?.offline ?? false);
  } catch (err) {
    console.warn("calendars not listed", err);
    lists ??= { calendars: [], projects: [], repositories: [] };
  }
}

// Once with the first data, so that the menu opens full, then whenever it is opened.
const ready = $derived(app.loaded !== null);
$effect(() => {
  if (ready) untrack(refreshLists);
});
$effect(() => {
  if (open) untrack(refreshLists);
});

$effect(() => {
  if (!open) return;
  untrack(() => {
    const first = byKey ? nav.querySelector<HTMLElement>(".item, .go") : null;
    (first ?? nav).focus({ preventScroll: true });
  });
});

/** The switches move at once; if the change fails they go back to what Windar really has. */
async function show(changed: ShowOption[], on: boolean): Promise<void> {
  for (const option of changed) option.shown = on;
  saving++;
  let failed: unknown = null;
  try {
    await app.setShown(
      changed.map((o) => o.key),
      on,
    );
  } catch (err) {
    failed = err;
  }
  saving--;
  if (failed) {
    app.error = t`Not saved. ${errorText(failed)}`;
    await refreshLists();
  }
}

function setTheme(theme: Settings["theme"]): void {
  changeSettings(app.accounts, { theme }).catch((err: unknown) => {
    app.error = t`Not saved. ${errorText(err)}`;
  });
}

async function refresh(): Promise<void> {
  if (refreshing) return;
  refreshing = true;
  turns++;
  await Promise.all([app.load(true), refreshLists()]);
  refreshing = false;
}

/** The row under the pointer or with the focus, which the highlight slides to. */
let glow = $state<{ top: number; on: boolean }>({ top: 0, on: false });
const light = (e: { currentTarget: HTMLElement }) => (glow = { top: e.currentTarget.offsetTop, on: true });
const dim = () => (glow = { ...glow, on: false });

function onkeydown(e: KeyboardEvent): void {
  const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
  if (!step) return;
  e.preventDefault();
  const buttons = [...nav.querySelectorAll<HTMLElement>("button:not([tabindex='-1'])")];
  const at = buttons.indexOf(document.activeElement as HTMLElement);
  const next = at < 0 && step < 0 ? buttons.length - 1 : (at + step + buttons.length) % buttons.length;
  buttons[next]?.focus();
}
</script>

{#snippet row(option: ShowOption, i: number)}
  {@const n = counts.get(option.key) ?? 0}
  <button
    class="item enter"
    role="switch"
    aria-checked={option.shown}
    aria-label={option.name}
    title={option.shown && n ? t`${option.name}: ${n} in what is on screen` : option.name}
    style:--c={option.color ?? "var(--off)"}
    style:--i={Math.min(i, 12)}
    onclick={() => show([option], !option.shown)}
    onpointerenter={light}
    onfocus={light}
    onblur={dim}
  >
    <span class="box"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="m3 8.5 3.3 3.3L13 4.8" /></svg></span>
    <span class="label">{option.name}</span>
    {#if option.shown && n}<span class="number">{n}</span>{/if}
  </button>
{/snippet}

<div class="scrim" class:open role="presentation" onclick={onclose}></div>
<!-- svelte-ignore a11y_no_noninteractive_element_interactions (the arrows move between its buttons) -->
<nav bind:this={nav} class:open aria-label={t("Menu")} inert={!open} tabindex="-1" {onkeydown}>
  <div class="head enter">
    <h2>{t("Calendars")}</h2>
    {#if all.length}
      <span class="hint">{shown === all.length ? t("all shown") : t`${shown} of ${all.length} shown`}</span>
      <button class="all" onclick={() => show(all.filter((o) => o.shown === (shown === all.length)), shown < all.length)}
        >{shown === all.length ? t("Hide all") : t("Show all")}</button
      >
    {/if}
  </div>
  <div class="scroller">
    {#if lists}
      <div class="list" role="presentation" onpointerleave={dim}>
        <span class="glow" class:on={glow.on} style:translate="0 {glow.top}px"></span>
        {#each lists.calendars as option, i (option.key)}{@render row(option, i)}{/each}
        {#if lists.projects.length}
          <h3 class="enter" style:--i={Math.min(lists.calendars.length, 12)}>Todoist</h3>
          {#each lists.projects as option, i (option.key)}{@render row(option, (lists?.calendars.length ?? 0) + i)}{/each}
        {/if}
        {#if lists.repositories.length}
          <h3 class="enter" style:--i={12}>GitHub</h3>
          {#each lists.repositories as option (option.key)}{@render row(option, 12)}{/each}
        {/if}
      </div>
      {#if all.length === 0}
        <p class="none">{app.status?.offline ? t("Its list could not be loaded right now") : t("No calendars yet")}</p>
      {/if}
    {:else}
      <p class="none">{t("Loading your calendars…")}</p>
    {/if}
  </div>

  <div class="foot enter" style:--i={8}>
    <Segmented label={t("Theme")} width={316} value={prefs.theme} options={themeOptions()} onpick={setTheme} />
    <hr />
    <button class="go" onclick={oncalendars}>
      <svg class="icon" viewBox="0 0 24 24" aria-hidden="true"
        ><rect x="3.5" y="5" width="17" height="15.5" rx="3" /><path
          d="M3.5 10h17M8 2.8v4M16 2.8v4M12 12.7v5M9.5 15.2h5"
        /></svg
      >
      <span class="label">{t("My calendars")}</span>
      <span class="hint">{services ? count(services, "service") : t("Connect")}</span>
      <svg class="arrow" viewBox="0 0 12 20" aria-hidden="true"><path d="m3 3 6 7-6 7" /></svg>
    </button>
    <button class="go" onclick={onsettings}>
      <svg class="icon" viewBox="0 0 24 24" aria-hidden="true"
        ><path d="M4 7h9.5M18.5 7H20M4 17h1.500M10.500 17H20" /><circle cx="16" cy="7" r="2.5" /><circle
          cx="8"
          cy="17"
          r="2.5"
        /></svg
      >
      <span class="label">{t("Settings")}</span>
      <svg class="arrow" viewBox="0 0 12 20" aria-hidden="true"><path d="m3 3 6 7-6 7" /></svg>
    </button>
    <div class="pair">
      <button class="go" onclick={onprint} title="Ctrl+P">
        <svg class="icon" viewBox="0 0 24 24" aria-hidden="true"
          ><path d="M7 8V3.500h10V8M7 17H4.500V9.500a1.500 1.500 0 0 1 1.500-1.500h12a1.500 1.500 0 0 1 1.500 1.500V17H17M7 14h10v6.500H7z" /></svg
        >
        <span class="label">{t("Print")}</span>
      </button>
      <button class="go" onclick={onexport}>
        <svg class="icon" viewBox="0 0 24 24" aria-hidden="true"
          ><path d="M12 15V3.500M8 7.500l4-4 4 4M4.500 13v5.500a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2V13" /></svg
        >
        <span class="label">{t("Export")}</span>
      </button>
    </div>
    <div class="fresh" class:refreshing class:offline={app.status?.offline}>
      <span class="pulse"></span>
      <span class="label" role="status">{refreshing ? t("Refreshing…") : updatedText(app.status, now)}</span>
      <button class="again" aria-label={t("Refresh now")} title={t("Refresh now")} onclick={refresh}>
        <svg viewBox="0 0 24 24" style:rotate="{turns * 360}deg" aria-hidden="true"
          ><path d="M20 12a8 8 0 1 1-2.500-5.800M20 3.500v4.700h-4.700" /></svg
        >
      </button>
    </div>
  </div>
</nav>

<style>
  .scrim {
    position: absolute;
    inset: 72px 0 0;
    z-index: 6;
    background: light-dark(rgb(0 0 0 / 0.13), rgb(0 0 0 / 0.34));
    opacity: 0;
    pointer-events: none;
    transition: opacity 300ms ease;
  }
  .scrim.open {
    opacity: 1;
    pointer-events: auto;
  }
  nav {
    position: absolute;
    top: 72px;
    left: 0;
    bottom: 0;
    z-index: 7;
    width: 340px;
    box-sizing: border-box;
    padding: 4px 12px 10px;
    display: flex;
    flex-direction: column;
    background: var(--panel);
    border-right: 1px solid var(--edge);
    outline: none;
    transform: translateX(-100%);
    visibility: hidden;
    transition:
      transform 300ms cubic-bezier(0.4, 0, 0.7, 0.2),
      visibility 300ms;
  }
  nav.open {
    transform: none;
    visibility: visible;
    /* Visible at once on opening, so that the focus can go in. */
    transition: transform 420ms cubic-bezier(0.2, 0.8, 0.2, 1);
  }
  nav.open .enter {
    animation: enter 420ms cubic-bezier(0.2, 0.8, 0.2, 1) backwards;
    animation-delay: calc(var(--i, 0) * 24ms);
  }
  @keyframes enter {
    from {
      opacity: 0;
      transform: translateX(-22px);
    }
  }
  button {
    text-align: left;
  }
  button:focus-visible {
    outline-offset: -2px;
  }
  svg {
    flex-shrink: 0;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.8;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .head {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-shrink: 0;
    height: 38px;
    padding: 0 4px 0 10px;
  }
  h2,
  h3 {
    margin: 0;
    font-size: 15px;
    font-weight: 700;
  }
  h3 {
    padding: 10px 10px 6px;
    font-size: 13px;
    font-weight: 600;
    color: var(--text-dim);
  }
  .hint {
    font-size: 13px;
    color: var(--text-dim);
    white-space: nowrap;
  }
  .all {
    height: 28px;
    margin-left: auto;
    padding: 0 10px;
    border-radius: 999px;
    font-size: 13px;
    color: var(--text-soft);
    white-space: nowrap;
  }
  .all:hover,
  .again:hover {
    background: var(--raised);
  }
  .scroller {
    flex: 1;
    min-height: 0;
    overflow: hidden auto;
  }
  .list {
    position: relative;
  }
  .glow {
    position: absolute;
    inset: 0 0 auto;
    height: 38px;
    border-radius: 11px;
    background: var(--raised);
    opacity: 0;
    transition:
      translate 200ms cubic-bezier(0.2, 0.8, 0.2, 1),
      opacity 160ms ease;
  }
  .glow.on {
    opacity: 1;
  }
  .item {
    position: relative;
    display: flex;
    align-items: center;
    gap: 12px;
    width: 100%;
    height: 38px;
    padding: 0 12px 0 10px;
    border-radius: 11px;
    font-size: 14.5px;
  }
  .label {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    transition: color 200ms ease;
  }
  .item[aria-checked="false"] .label {
    color: var(--muted);
  }
  /* The calendar's color, light or dark enough to be seen on this theme. */
  .box {
    --seen: light-dark(oklch(from var(--c) min(l, 0.6) c h), oklch(from var(--c) max(l, 0.68) c h));
    display: grid;
    place-items: center;
    flex-shrink: 0;
    width: 20px;
    height: 20px;
    box-sizing: border-box;
    border: 2px solid var(--seen);
    border-radius: 7px;
    background: var(--seen);
    color: light-dark(#ffffff, #111111);
    forced-color-adjust: none;
    transition:
      background 200ms ease,
      scale 300ms cubic-bezier(0.3, 1.3, 0.5, 1);
  }
  .item:active .box {
    scale: 0.8;
  }
  .item[aria-checked="false"] .box {
    background: transparent;
  }
  .box svg {
    width: 12px;
    height: 12px;
    stroke-width: 2.8;
    stroke-dasharray: 16;
    transition: stroke-dashoffset 220ms ease;
  }
  .item[aria-checked="false"] .box svg {
    stroke-dashoffset: 16;
  }
  .number {
    font-size: 13px;
    font-variant-numeric: tabular-nums;
    color: var(--text-dim);
  }
  .none {
    margin: 0;
    padding: 8px 10px;
    font-size: 14px;
    color: var(--text-dim);
  }
  .foot {
    flex-shrink: 0;
    padding-top: 12px;
  }
  hr {
    height: 1px;
    margin: 12px 8px 8px;
    border: 0;
    background: var(--edge);
  }
  .pair {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 6px;
  }
  .go {
    display: flex;
    align-items: center;
    gap: 13px;
    width: 100%;
    height: 46px;
    padding: 0 14px 0 10px;
    border-radius: 12px;
    font-size: 15px;
    font-weight: 600;
    transition: background 160ms ease;
  }
  .go:hover {
    background: var(--raised);
  }
  .go .hint {
    font-weight: 400;
  }
  .icon {
    width: 21px;
    height: 21px;
  }
  .arrow {
    width: 8px;
    height: 14px;
    stroke-width: 2.4;
    color: var(--muted);
    transition: translate 220ms cubic-bezier(0.2, 0.8, 0.2, 1);
  }
  .go:hover .arrow {
    translate: 4px 0;
  }
  .fresh {
    display: flex;
    align-items: center;
    gap: 11px;
    height: 40px;
    padding: 0 6px 0 16px;
    font-size: 13px;
    color: var(--text-dim);
  }
  .pulse {
    width: 8px;
    height: 8px;
    flex-shrink: 0;
    border-radius: 50%;
    background: var(--green-text);
  }
  .offline .pulse {
    background: var(--muted);
  }
  .refreshing .pulse {
    background: var(--blue);
    animation: pulse 800ms ease-in-out infinite alternate;
  }
  @keyframes pulse {
    to {
      scale: 1.6;
      opacity: 0.5;
    }
  }
  .again {
    display: grid;
    place-items: center;
    width: 34px;
    height: 34px;
    border-radius: 50%;
    color: var(--text-soft);
  }
  .again svg {
    width: 17px;
    height: 17px;
    transition: rotate 900ms cubic-bezier(0.4, 0, 0.2, 1);
  }
  @media (prefers-reduced-motion: reduce) {
    .scrim,
    nav,
    nav.open,
    nav *,
    .go .arrow {
      transition: none !important;
    }
    nav.open .enter,
    .refreshing .pulse {
      animation: none;
    }
  }
</style>
