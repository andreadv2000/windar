/** How the main window's top bar shares its width between the date, the views and the search. */
import type { Settings } from "./types";

export type TopBarStyle = Settings["topBar"];
/** At rest, pointed at, or in use (typing, or with text in it). */
export type SearchUse = "rest" | "peek" | "open";

/** Widths in pixels, as measured. */
export interface TopBarSizes {
  /** The whole bar. */
  bar: number;
  /** The Previous / Today / Next group. */
  nav: number;
  /** The date in large type, the small label next to it, the date's short form, and that without its extras. */
  main: number;
  badge: number;
  compact: number;
  shortest: number;
  /** The weather beside the search, with its temperature; 0 = there is none. */
  weather: number;
  /** The window buttons; 0 in the browser. */
  buttons: number;
}

export interface TopBarLayout {
  /** The style in use: the chosen one, or a smaller one if the window has no room for it. */
  style: TopBarStyle;
  /** Width of the search; `SEARCH_ICON` while it is only its icon. */
  search: number;
  /** Width of the weather: whole, `SEARCH_ICON` for its icon only, or 0 where not even that fits. */
  weather: number;
  /** Width of each view's button. */
  segment: number;
  /** The views by their initial. */
  letters: boolean;
  /** Only the current view is left. */
  oneView: boolean;
  title: boolean;
  /** The narrow style's date without the week number. */
  shortest: boolean;
  badge: boolean;
  /** The second line, under the date. */
  sub: boolean;
  /** The views in the middle of the bar; else next to the search, leaving the date all the room. */
  centered: boolean;
}

export const SEARCH_ICON = 40;
export const PADDING = 18;
export const GAP = 14;
/** Around the views' buttons: padding and border. */
const VIEWS_EDGE = 10;
/** Four views, and the button of the others. */
export const VIEWS = 5;
/** Between the weather, the search and the window buttons, or the bar's edge. */
const END = 12;
/** Less than this and the placeholder or what is typed no longer fits. */
const LEAST_PEEK = 215;
const LEAST_OPEN = 260;
/** The full style is worth it with this much, the small label having given way. */
const LEAST_FULL = 220;
const LEAST_TITLE = 48;
/** The views' buttons in the smallest windows. */
const LEAST_SEGMENT = 34;
/** Kept for the longest usual date and navigation, so that moving in time does not change the style. */
const USUAL_MAIN = 160;
const USUAL_NAV = 152;

const SEGMENT = { full: 74, standard: 72, narrow: 40 };
const LETTER = { full: 42, standard: 42, narrow: 40 };
const PEEK = { full: 300, standard: 240, narrow: 240 };
const OPEN = { full: 440, standard: 425, narrow: 330 };

const viewsWidth = (segment: number, count = VIEWS) => segment * count + VIEWS_EDGE;

export function topBarLayout(chosen: TopBarStyle, use: SearchUse, sizes: TopBarSizes): TopBarLayout {
  const { nav, main, badge, compact, shortest } = sizes;
  let { weather } = sizes;
  // What the date, the views and the search have to share.
  const space = sizes.bar - PADDING - END - sizes.buttons;
  /** What is left for the search. */
  const room = (title: number, views: number, navigation = nav) =>
    space - navigation - (title ? title + GAP : 0) - views - 2 * GAP - (weather ? weather + END : 0);

  const usual = (style: "full" | "standard") =>
    room(Math.max(main, USUAL_MAIN), viewsWidth(SEGMENT[style]), Math.max(nav, USUAL_NAV));
  let style = chosen;
  // The full style is about the open search, beside which the weather is only its icon.
  const folding = weather ? weather - SEARCH_ICON : 0;
  if (style === "full" && usual("full") + folding < LEAST_FULL) style = "standard";
  if (style === "standard" && usual("standard") < SEARCH_ICON) style = "narrow";

  const segment = SEGMENT[style];
  if (style === "narrow" && weather) {
    // Its icon may cost the week number, never the date; the days have their weather too.
    weather = SEARCH_ICON;
    if (room(shortest, viewsWidth(segment)) < SEARCH_ICON) weather = 0;
  }
  const rest: TopBarLayout = {
    style,
    search: SEARCH_ICON,
    weather,
    segment,
    letters: style === "narrow",
    oneView: false,
    title: true,
    shortest: false,
    badge: style !== "narrow" && room(main + badge, viewsWidth(segment)) >= SEARCH_ICON,
    sub: style !== "narrow",
    centered: true,
  };
  if (style === "narrow") {
    /** Room for the date next to buttons of this width. */
    const left = (width: number) => room(0, viewsWidth(width)) - SEARCH_ICON - GAP;
    if (left(segment) < compact) {
      rest.shortest = true;
      const missing = Math.max(0, shortest - left(segment));
      rest.segment = Math.max(LEAST_SEGMENT, segment - Math.ceil(missing / VIEWS));
    }
    rest.title = left(rest.segment) >= Math.min(LEAST_TITLE, shortest);
    if (!rest.title)
      rest.segment = Math.min(segment, Math.floor((room(0, VIEWS_EDGE) - SEARCH_ICON) / VIEWS));
    const half = (sizes.bar - PADDING - viewsWidth(segment)) / 2 - GAP;
    rest.centered =
      half >= nav + GAP + compact &&
      half >= SEARCH_ICON + END + sizes.buttons + (weather ? weather + END : 0);
  }
  const title = style === "narrow" ? compact : main;

  if (use === "peek") {
    // Pointing only makes the small label give way: anything more would move what is being pointed at.
    const whole = room(title + (rest.badge ? badge : 0), viewsWidth(segment));
    if (whole >= PEEK[style]) return { ...rest, search: PEEK[style] };
    if (weather && room(title, viewsWidth(segment)) < LEAST_PEEK) weather = SEARCH_ICON;
    const search = Math.min(PEEK[style], room(title, viewsWidth(segment)));
    return search >= LEAST_PEEK ? { ...rest, badge: false, weather, search } : rest;
  }
  if (use === "open") {
    if (weather) weather = SEARCH_ICON;
    rest.weather = weather;
    if (style === "full") {
      const search = Math.min(OPEN.full, room(main, viewsWidth(segment)));
      if (search >= LEAST_FULL) return { ...rest, badge: false, search };
    }
    const folded = {
      ...rest,
      segment: style === "narrow" ? rest.segment : LETTER[style],
      letters: true,
      badge: false,
      sub: false,
    };
    if (style !== "narrow") {
      const search = Math.min(OPEN[style], room(main, viewsWidth(folded.segment)));
      if (search >= LEAST_OPEN) return { ...folded, search };
    }
    const search = Math.min(OPEN[style], room(0, viewsWidth(folded.segment, 1)));
    return { ...folded, title: false, oneView: true, centered: true, search: Math.max(search, SEARCH_ICON) };
  }
  return rest;
}
