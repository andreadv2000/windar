import { describe, expect, it } from "vitest";
import { SEARCH_ICON, type SearchUse, type TopBarStyle, topBarLayout } from "./topBar";

const sizes = (bar: number) => ({
  bar,
  nav: 138,
  main: 125,
  badge: 85,
  compact: 140,
  shortest: 95,
  buttons: 138,
});
const layout = (chosen: TopBarStyle, use: SearchUse, bar: number) => topBarLayout(chosen, use, sizes(bar));

describe("topBarLayout", () => {
  it("uses the chosen style, or a smaller one when the window has no room for it", () => {
    const styles = (chosen: TopBarStyle) => [1580, 1100, 760].map((bar) => layout(chosen, "rest", bar).style);
    expect(styles("full")).toEqual(["full", "standard", "narrow"]);
    expect(styles("standard")).toEqual(["standard", "standard", "narrow"]);
    expect(styles("narrow")).toEqual(["narrow", "narrow", "narrow"]);
  });

  it("has room for the full style on a maximized 1920 px screen at 125%", () => {
    const bar = 1920 / 1.25 - 340;
    expect(layout("full", "rest", bar).style).toBe("full");
    expect(layout("full", "open", bar)).toMatchObject({ style: "full", letters: false, sub: true });
    // The longest usual date must not change the style.
    expect(topBarLayout("full", "rest", { ...sizes(bar), main: 180 }).style).toBe("full");
  });

  it("is only an icon at rest", () => {
    for (const bar of [1580, 1100, 760]) expect(layout("full", "rest", bar).search).toBe(SEARCH_ICON);
  });

  it("folds only the small label at full width", () => {
    expect(layout("full", "peek", 1580)).toMatchObject({ search: 300, badge: true, letters: false });
    expect(layout("full", "open", 1300)).toMatchObject({
      badge: false,
      sub: true,
      letters: false,
      title: true,
    });
  });

  it("folds the views to initials and the date to one line in a standard window", () => {
    expect(layout("standard", "peek", 1100)).toMatchObject({ badge: false, sub: true, letters: false });
    expect(layout("standard", "open", 1100)).toMatchObject({
      search: 407,
      sub: false,
      letters: true,
      title: true,
    });
  });

  it("keeps only the current view in a narrow window, and opens there with a click only", () => {
    expect(layout("full", "peek", 760).search).toBe(SEARCH_ICON);
    expect(layout("full", "open", 760)).toMatchObject({ search: 330, title: false, oneView: true });
  });

  it("opens when pointed at in the narrow style too, if there is room", () => {
    expect(layout("narrow", "peek", 1580).search).toBe(240);
  });

  it("drops the week number and squeezes the views before cutting the date", () => {
    expect(layout("full", "rest", 760)).toMatchObject({ shortest: false, segment: 40 });
    expect(layout("full", "rest", 680)).toMatchObject({ shortest: true, title: true, segment: 37 });
    expect(layout("full", "rest", 640)).toMatchObject({ shortest: true, title: true, segment: 34 });
    expect(layout("full", "rest", 540)).toMatchObject({ title: false, segment: 31 });
  });

  it("never needs more than the bar has", () => {
    for (const chosen of ["full", "standard", "narrow"] as const)
      for (const use of ["rest", "peek", "open"] as const)
        for (let bar = 560; bar <= 2200; bar += 7) {
          const s = sizes(bar);
          const l = topBarLayout(chosen, use, s);
          const views = l.segment * (l.oneView ? 1 : 5) + 10;
          // In the narrow style the date is cut with an ellipsis instead.
          const date = l.title && l.style !== "narrow" ? s.main + (l.badge ? s.badge : 0) + 14 : 0;
          const needed = 18 + s.nav + date + 14 + views + 14 + l.search + 12 + s.buttons;
          expect(needed, `${chosen} ${use} ${bar}`).toBeLessThanOrEqual(bar);
        }
  });
});
