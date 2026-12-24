<script lang="ts">
import {
  EXTRA_MODES,
  type ExtraMode,
  isExtra,
  MAIN_MODES,
  VIEW_LABELS,
  type ViewHeading,
  type ViewMode,
} from "../../calendarView";
import { t } from "../../i18n";
import { keysText, withKeys } from "../../shortcut";
import { SEARCH_ICON, type TopBarStyle, topBarLayout } from "../../topBar";
import type { WindowAction } from "../../types";
import type { Sky } from "../../weather";
import ContextMenu from "./ContextMenu.svelte";
import WeatherIcon from "./WeatherIcon.svelte";
import WindowButtons from "./WindowButtons.svelte";

/**
 * The main window's title bar: navigation, the date, the view switch, the weather, search and the window
 * buttons.
 * The search is an icon that opens into a field when pointed at or used; the date and the views fold
 * just enough to make room for it.
 */
interface Props {
  heading: ViewHeading;
  mode: ViewMode;
  /** The style chosen in Settings. */
  topBar: TopBarStyle;
  maximized: boolean;
  /** False in the browser (development): no window buttons. */
  native: boolean;
  /** The search field's text. */
  query: string;
  /** The search field is in use: it opens fully and gets a ring. */
  searchActive: boolean;
  /** The search field and its box, for focusing (Ctrl+F) and anchoring the results under it. */
  searchInput?: HTMLInputElement;
  searchBox?: HTMLElement;
  /** The weather now; null until it is known. `sky` null: there is no city yet. `old`: the last known. */
  weather: { sky: Sky | null; text: string; label: string; old: boolean; open: boolean } | null;
  weatherButton?: HTMLButtonElement;
  onweather: () => void;
  onsearchfocus: () => void;
  onsearchkey: (e: KeyboardEvent) => void;
  /** Focus left the field, for `to` (null: left the window). */
  onsearchblur: (to: Element | null) => void;
  onstep: (delta: number) => void;
  ontoday: () => void;
  onmode: (mode: ViewMode) => void;
  onwindow: (action: WindowAction) => void;
}

let {
  heading,
  mode,
  topBar,
  maximized,
  native,
  query = $bindable(),
  searchActive,
  searchInput = $bindable(),
  searchBox = $bindable(),
  weather,
  weatherButton = $bindable(),
  onweather,
  onsearchfocus,
  onsearchkey,
  onsearchblur,
  onstep,
  ontoday,
  onmode,
  onwindow,
}: Props = $props();

/** A pointer that only passes over the icon does not open it; one that slips off has time to come back. */
const OPEN_DELAY_MS = 90;
const CLOSE_DELAY_MS = 350;
let pointed = $state(false);
let timer: ReturnType<typeof setTimeout> | undefined;

function point(on: boolean): void {
  clearTimeout(timer);
  timer = setTimeout(() => (pointed = on), on ? OPEN_DELAY_MS : CLOSE_DELAY_MS);
}
$effect(() => () => clearTimeout(timer));

let bar = $state(0);
let nav = $state(0);
let main = $state(0);
let badge = $state(0);
let compact = $state(0);
let shortest = $state(0);
let buttons = $state(0);
let weatherText = $state(0);
/** The icon and the room around it and the text. */
const WEATHER_EDGE = 50;
const WEATHER_WIDTH = 78;
const weatherWidth = $derived(weather ? Math.max(WEATHER_WIDTH, weatherText + WEATHER_EDGE) : 0);

const use = $derived(searchActive || query !== "" ? "open" : pointed ? "peek" : "rest");
const layout = $derived(
  topBarLayout(topBar, use, { bar, nav, main, badge, compact, shortest, weather: weatherWidth, buttons }),
);
/** The week without its number; the other views' short dates have nothing to spare. */
const brief = $derived(mode === "week" || mode === "workweek" ? heading.main : heading.compact);
const open = $derived(layout.search > SEARCH_ICON);

/** Nothing moves until the first sizes are in. */
let ready = $state(false);
$effect(() => {
  if (!bar || ready) return;
  const frame = requestAnimationFrame(() => (ready = true));
  return () => cancelAnimationFrame(frame);
});

/** The last button is for the other views: it has the name of the one in use. */
const extra = $derived<ExtraMode | null>(isExtra(mode) ? mode : null);
const index = $derived(extra ? MAIN_MODES.length : (MAIN_MODES as readonly ViewMode[]).indexOf(mode));
const widths = $derived(
  [...MAIN_MODES, null].map((_, i) => (layout.oneView && i !== index ? 0 : layout.segment)),
);
const shortName = (m: ExtraMode) => (m === "workweek" ? t("Work|view") : nameOf(m));
const nameOf = (m: ViewMode) => t(VIEW_LABELS[m]);
let more = $state<HTMLButtonElement>();
let menu = $state<{ x: number; y: number } | null>(null);

function openMore(): void {
  const box = more?.getBoundingClientRect();
  if (box) menu = { x: box.left, y: box.bottom + 8 };
}
const sum = (list: number[]) => list.reduce((a, b) => a + b, 0);
// When another view is picked the pill's leading edge goes first and the trailing edge catches up;
// while the views fold it follows them exactly.
let move = $state<"forward" | "back" | "fold">("fold");
let previous = -1;
$effect.pre(() => {
  void layout;
  if (previous >= 0) move = index === previous ? "fold" : index > previous ? "forward" : "back";
  previous = index;
});

function clear(): void {
  query = "";
  searchInput?.focus();
}
</script>

<header class="toolbar {layout.style}" class:native class:ready bind:clientWidth={bar}>
  <div class="left" class:whole={layout.style !== "narrow" && layout.title}>
  <div class="nav" role="group" bind:offsetWidth={nav} aria-label={t("Move in time")}>
    <button class="step" aria-label={t("Previous")} title={t("Previous (←)")} onclick={() => onstep(-1)}>
      <svg viewBox="0 0 12 20" aria-hidden="true"><path d="M9 3 3 10l6 7" /></svg>
    </button>
    <button
      class="today"
      class:away={!heading.current}
      title={heading.current ? t("Already showing today") : withKeys(t("Back to today"), "app-today")}
      onclick={ontoday}
    >
      <span class="dot" aria-hidden="true"></span>{t("Today")}
    </button>
    <button class="step" aria-label={t("Next")} title={t("Next (→)")} onclick={() => onstep(1)}>
      <svg viewBox="0 0 12 20" aria-hidden="true"><path d="m3 3 6 7-6 7" /></svg>
    </button>
  </div>

  <!-- Drag here to move the window; double-click to maximize. -->
  <div class="drag title-area titlebar">
    <h1 class="heading" class:gone={!layout.title} aria-live="polite" title={heading.compact}>
      <span class="lines">
        <span class="line">
          <span class="main">{layout.style !== "narrow" ? heading.main : layout.shortest ? brief : heading.compact}</span>
          <span class="badge" class:gone={!layout.badge || !heading.badge}>
            <span class="clip"
              ><span class="tag" class:now={heading.current}>{heading.badge}</span></span
            >
          </span>
        </span>
        <span class="sub" class:gone={!layout.sub}
          ><span class="clip">{heading.sub}</span></span
        >
      </span>
    </h1>
    <!-- The date's parts, unseen, to know the room they need. -->
    <span class="measure" aria-hidden="true">
      <span class="main" bind:offsetWidth={main}>{heading.main}</span>
      <span class="tag-size" bind:offsetWidth={badge}>{#if heading.badge}<span class="tag">{heading.badge}</span>{/if}</span>
      <span class="main short" bind:offsetWidth={compact}>{heading.compact}</span>
      <span class="main short" bind:offsetWidth={shortest}>{brief}</span>
    </span>
  </div>
  </div>

  <div class="modes" class:letters={layout.letters} role="tablist" aria-label={t("View")}>
    <span
      class="pill {move}"
      style:left="calc(var(--pad) + {sum(widths.slice(0, index))}px)"
      style:right="calc(var(--pad) + {sum(widths.slice(index + 1))}px)"
      aria-hidden="true"
    ></span>
    {#each MAIN_MODES as m, i (m)}
      <button
        role="tab"
        class="mode"
        class:active={mode === m}
        aria-selected={mode === m}
        aria-label={nameOf(m)}
        title={withKeys(nameOf(m), `app-${m}`)}
        inert={widths[i] === 0}
        style:width="{widths[i]}px"
        onclick={() => onmode(m)}
        ><span class="full-name">{nameOf(m)}</span><span class="letter" aria-hidden="true">{nameOf(m)[0]}</span></button
      >
    {/each}
    <button
      bind:this={more}
      class="mode"
      class:active={extra}
      role="tab"
      aria-selected={extra !== null}
      aria-haspopup="menu"
      aria-expanded={menu !== null}
      aria-label={extra ? nameOf(extra) : t("Other views")}
      title={extra ? nameOf(extra) : t("Other views")}
      inert={widths[index === MAIN_MODES.length ? index : MAIN_MODES.length] === 0}
      style:width="{widths[MAIN_MODES.length]}px"
      onclick={openMore}
      ><span class="full-name">{extra ? shortName(extra) : t("More")}</span><span class="letter" aria-hidden="true"
        >{extra ? nameOf(extra)[0] : "…"}</span
      ></button
    >
  </div>

  <div class="right" class:tight={!layout.centered}>
    <div class="drag titlebar"></div>
    {#if weather}
      <button
        class="weather"
        class:small={layout.weather <= SEARCH_ICON}
        class:old={weather.old}
        class:on={weather.open}
        hidden={layout.weather === 0}
        style:width="{layout.weather}px"
        aria-label={weather.label}
        aria-haspopup="dialog"
        aria-expanded={weather.open}
        title={weather.label}
        bind:this={weatherButton}
        onclick={onweather}
      >
        <WeatherIcon sky={weather.sky} />
        <span class="degrees" class:words={!weather.sky} bind:offsetWidth={weatherText}>{weather.text}</span>
      </button>
    {/if}
    <!-- svelte-ignore a11y_no_noninteractive_element_interactions (pointing only previews what focus opens) -->
    <label
      class="search"
      class:open
      class:active={searchActive}
      style:width="{layout.search}px"
      title={open ? undefined : withKeys(t("Search"), "app-search")}
      bind:this={searchBox}
      onmouseenter={() => point(true)}
      onmouseleave={() => point(false)}
    >
      <svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5.5" /><path d="m13 13 4.5 4.5" /></svg>
      <span class="inside">
        <input
          bind:this={searchInput}
          bind:value={query}
          type="search"
          placeholder={t("Search events and tasks")}
          aria-label={t("Search events and tasks")}
          spellcheck="false"
          autocomplete="off"
          onfocus={onsearchfocus}
          onclick={onsearchfocus}
          onkeydown={onsearchkey}
          onblur={(e) => onsearchblur(e.relatedTarget as Element | null)}
        />
        {#if query}
          <button class="clear" aria-label={t("Clear the search")} onmousedown={(e) => e.preventDefault()} onclick={clear}>
            <svg viewBox="0 0 20 20" aria-hidden="true"><path d="m4 4 12 12M16 4 4 16" /></svg>
          </button>
        {:else if !searchActive && layout.search >= 290}<kbd>Ctrl F</kbd>{/if}
      </span>
    </label>
    {#if native}<div class="buttons" bind:offsetWidth={buttons}><WindowButtons {maximized} {onwindow} /></div>{/if}
  </div>
</header>

{#if menu}
  <ContextMenu
    {...menu}
    label={t("Other views")}
    items={EXTRA_MODES.map((m) => ({ label: nameOf(m), keys: keysText(`app-${m}`), action: () => onmode(m) }))}
    onclose={() => (menu = null)}
  />
{/if}

<style>
  .toolbar {
    --soft: 420ms cubic-bezier(0.2, 0.8, 0.2, 1);
    container: bar / inline-size;
    display: flex;
    align-items: center;
    gap: 14px;
    height: 72px;
    padding-left: 18px;
    box-sizing: border-box;
    border-bottom: 1px solid var(--line);
    overflow: hidden;
  }
  .left,
  .right {
    flex: 1 1 0;
    display: flex;
    align-items: center;
    align-self: stretch;
  }
  .left {
    gap: 14px;
    min-width: 0;
  }
  /* The date is never cut, except in the narrow style. */
  .left.whole {
    min-width: max-content;
  }
  .right {
    gap: 12px;
  }
  .right.tight {
    flex: 0 0 auto;
  }
  .toolbar:not(.native) .right {
    padding-right: 12px;
  }
  .nav,
  .modes,
  .search,
  .buttons {
    flex-shrink: 0;
  }
  .buttons {
    align-self: flex-start;
  }
  .nav {
    display: flex;
    align-items: center;
    height: 40px;
    padding: 0 3px;
    border-radius: 999px;
    background: var(--raised);
  }
  .step,
  .today {
    height: 34px;
    border: 0;
    border-radius: 999px;
    background: none;
    transition:
      background 140ms ease,
      color 140ms ease;
  }
  .step {
    width: 34px;
    display: grid;
    place-items: center;
    color: var(--text-soft);
  }
  .step:hover,
  .today:hover {
    background: var(--raised-2);
  }
  .today {
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 0 13px;
    font-size: 15px;
    color: var(--faint);
  }
  .today.away {
    color: var(--text);
    font-weight: 600;
  }
  .today .dot {
    display: none;
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: var(--accent);
  }
  .today.away .dot {
    display: block;
  }
  svg {
    width: 18px;
    height: 18px;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.8;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .step svg {
    width: 9px;
    stroke-width: 2.2;
  }
  .drag {
    flex: 1 1 0;
    align-self: stretch;
    display: flex;
    align-items: center;
    min-width: 0;
  }
  .title-area {
    position: relative;
    flex: 1 1 auto;
  }
  .right .drag {
    margin-right: -12px;
  }
  /* What folds is a grid with a single track, from its full size to nothing. */
  .heading {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    min-width: 0;
    margin: 0;
    white-space: nowrap;
    font-weight: normal;
    font-variant-numeric: tabular-nums;
  }
  .lines {
    min-width: 0;
    overflow: hidden;
  }
  .line {
    display: flex;
    align-items: center;
  }
  .main {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    font-size: 23px;
    font-weight: 700;
    line-height: 1.2;
  }
  .narrow .main,
  .main.short {
    font-size: 17px;
  }
  .badge {
    display: grid;
    grid-template-columns: 1fr;
  }
  .sub {
    display: grid;
    grid-template-rows: 1fr;
    font-size: 13px;
    line-height: 18px;
    color: var(--muted);
  }
  .clip {
    min-width: 0;
    min-height: 0;
    overflow: hidden;
  }
  .heading.gone,
  .badge.gone {
    grid-template-columns: 0fr;
    opacity: 0;
  }
  .sub.gone {
    grid-template-rows: 0fr;
    opacity: 0;
  }
  .ready .heading,
  .ready .badge,
  .ready .sub {
    transition:
      grid-template-columns var(--soft),
      grid-template-rows var(--soft),
      opacity 180ms ease;
  }
  .tag {
    display: block;
    height: 20px;
    margin-left: 10px;
    padding: 0 8px;
    border-radius: 999px;
    background: var(--raised-2);
    color: var(--text-soft);
    font-size: 11px;
    font-weight: 600;
    line-height: 20px;
  }
  .tag.now {
    background: var(--glow);
    color: var(--soft-text);
  }
  .measure {
    position: absolute;
    display: flex;
    visibility: hidden;
    pointer-events: none;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }
  .measure > * {
    flex: none;
    overflow: visible;
  }
  .toolbar .measure .main:not(.short) {
    font-size: 23px;
  }
  .modes {
    --pad: 4px;
    position: relative;
    display: flex;
    padding: var(--pad);
    border-radius: 999px;
    background: light-dark(#e6e6eb, #262626);
    border: 1px solid light-dark(#dcdce2, #343434);
    box-shadow: inset 0 1px 2px light-dark(rgb(0 0 0 / 0.08), rgb(0 0 0 / 0.35));
  }
  /* The red pill under the chosen view. Left and right move on their own so it stretches while it
     slides: the edge it moves towards is fast and springy, the other follows a little later. */
  .pill {
    --lead: 280ms cubic-bezier(0.3, 1.35, 0.5, 1);
    --trail: 420ms cubic-bezier(0.4, 1.15, 0.45, 1) 40ms;
    position: absolute;
    top: var(--pad);
    bottom: var(--pad);
    border-radius: 999px;
    background: var(--accent);
    box-shadow:
      0 2px 10px color-mix(in srgb, var(--accent) 38%, transparent),
      inset 0 1px 0 rgb(255 255 255 / 0.18);
  }
  .ready .pill.fold {
    transition:
      left var(--soft),
      right var(--soft);
  }
  .ready .pill.back {
    transition:
      left var(--lead),
      right var(--trail);
  }
  .ready .pill.forward {
    transition:
      left var(--trail),
      right var(--lead);
  }
  .mode {
    position: relative;
    height: 36px;
    padding: 0;
    border: 0;
    border-radius: 999px;
    background: none;
    color: var(--text-dim);
    font-size: 15px;
    overflow: hidden;
  }
  .ready .mode {
    transition:
      width var(--soft),
      color 220ms ease,
      transform 160ms ease;
  }
  .full-name,
  .letter {
    position: absolute;
    inset: 0;
    display: grid;
    place-items: center;
    font-size: 14px;
    transition:
      opacity 180ms ease,
      transform var(--soft);
  }
  .letter,
  .letters .full-name {
    opacity: 0;
    transform: scale(0.7);
  }
  .letters .letter {
    opacity: 1;
    transform: none;
  }
  .mode:hover:not(.active) {
    color: var(--text);
  }
  .mode:active {
    transform: scale(0.94);
  }
  .mode.active {
    color: var(--on-accent);
    font-weight: 600;
  }
  .weather {
    flex-shrink: 0;
    display: flex;
    align-items: center;
    gap: 7px;
    height: 40px;
    box-sizing: border-box;
    padding: 0 0 0 9px;
    border: 0;
    border-radius: 999px;
    background: var(--raised);
    overflow: hidden;
    white-space: nowrap;
  }
  .weather[hidden] {
    display: none;
  }
  .ready .weather {
    transition:
      width var(--soft),
      background 160ms ease;
  }
  .weather:hover,
  .weather.on {
    background: var(--raised-2);
  }
  .weather.on {
    box-shadow: inset 0 0 0 1.5px var(--edge-2);
  }
  .degrees {
    flex: none;
    font-size: 16px;
    font-weight: 650;
    font-variant-numeric: tabular-nums;
    transition: opacity 200ms ease;
  }
  .degrees.words {
    font-size: 14px;
  }
  .small .degrees {
    opacity: 0;
  }
  .weather.old {
    color: var(--muted);
  }
  .weather.old :global(svg) {
    filter: grayscale(1);
    opacity: 0.75;
  }
  .search {
    display: flex;
    align-items: center;
    gap: 10px;
    height: 40px;
    box-sizing: border-box;
    padding: 0 11px;
    border: 1px solid transparent;
    border-radius: 999px;
    background: var(--raised);
    color: var(--text-soft);
    overflow: hidden;
    cursor: pointer;
  }
  .ready .search {
    transition:
      width var(--soft),
      background 180ms ease,
      border-color 160ms ease,
      box-shadow 160ms ease;
  }
  .search:hover {
    background: var(--raised-2);
  }
  .search.open {
    background: var(--raised);
    cursor: text;
  }
  .search.active {
    border-color: var(--accent);
    background: var(--card);
    box-shadow: 0 0 0 3px var(--glow);
  }
  .inside {
    flex: 1;
    min-width: 0;
    display: flex;
    align-items: center;
    gap: 8px;
    opacity: 0;
    transform: translateX(12px);
    transition:
      opacity 90ms ease,
      transform var(--soft);
  }
  .open .inside {
    opacity: 1;
    transform: none;
    transition:
      opacity 220ms ease 130ms,
      transform var(--soft);
  }
  .search svg {
    flex-shrink: 0;
    width: 16px;
    height: 16px;
    stroke-width: 2;
  }
  .search input {
    flex: 1;
    width: 0;
    padding: 0;
    min-width: 0;
    border: 0;
    background: none;
    color: var(--text);
    font: inherit;
    font-size: 14px;
    outline: none;
  }
  .search input::-webkit-search-cancel-button {
    display: none;
  }
  .clear {
    flex-shrink: 0;
    display: grid;
    place-items: center;
    width: 24px;
    height: 24px;
    margin-right: -5px;
    border-radius: 50%;
    color: var(--muted);
  }
  .clear:hover {
    background: var(--raised-2);
    color: var(--text);
  }
  .search .clear svg {
    width: 12px;
    height: 12px;
    stroke-width: 2.4;
  }
  .search input::placeholder {
    color: var(--faint);
  }
  kbd {
    flex-shrink: 0;
    height: 22px;
    padding: 0 7px;
    display: flex;
    align-items: center;
    border: 1px solid var(--edge);
    border-radius: 6px;
    font: inherit;
    font-size: 11px;
    color: var(--muted);
  }
  /* The smallest windows. */
  @container bar (max-width: 640px) {
    .step {
      width: 30px;
    }
    .today {
      padding: 0 8px;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .toolbar,
    .toolbar :global(*) {
      transition: none !important;
    }
  }
</style>
