/** Light, dark or the same as Windows: puts the choice on the page, where app.css reads it. */
import { language } from "./i18n";
import { prefs } from "./prefs.svelte";
import type { Settings } from "./types";

/** Fades to the theme; at once when nobody would see it, or with animations off in Windows. */
export function showTheme(theme: Settings["theme"]): void {
  const { dataset } = document.documentElement;
  if (dataset.theme === theme) return;
  const change = () => {
    dataset.theme = theme;
  };
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (still || document.hidden || !document.startViewTransition) change();
  // `ready` fails when the fade is skipped, for example by another change; the change itself is made.
  else document.startViewTransition(change).ready.catch(() => {});
}

/** WCAG contrast of two "#rrggbb" colors, 1 to 21. */
export function contrast(a: string, b: string): number {
  const light = (hex: string) =>
    [1, 3, 5]
      .map((i) => Number.parseInt(hex.slice(i, i + 2), 16) / 255)
      .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
      .reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0);
  const [high, low] = [light(a), light(b)].sort((x, y) => y - x);
  return (high + 0.05) / (low + 0.05);
}

/** `color`, moved towards black or white (`end`) until it can be read as text on `background`. */
export function readable(color: string, background: string, end: "#000000" | "#ffffff"): string {
  for (let step = 0; step <= 20; step++) {
    const mixed = [1, 3, 5].map((i) => {
      const from = Number.parseInt(color.slice(i, i + 2), 16);
      const to = Number.parseInt(end.slice(i, i + 2), 16);
      return Math.round(from + ((to - from) * step) / 20)
        .toString(16)
        .padStart(2, "0");
    });
    const candidate = `#${mixed.join("")}`;
    if (contrast(candidate, background) >= 4.5) return candidate;
  }
  return end;
}

/** Windows' accent color in place of Windar's red and blue, when it is chosen and known. */
function showAccent(accent: Settings["accent"], light: string | null, dark: string | null): void {
  const { dataset, style } = document.documentElement;
  if (accent === "windar" || !light || !dark) {
    delete dataset.accent;
    return;
  }
  // The darkest and the lightest grounds of the two themes: readable there, readable everywhere.
  style.setProperty("--windows-light", readable(light, "#e6e6ea", "#000000"));
  style.setProperty("--windows-dark", readable(dark, "#2a2a2a", "#ffffff"));
  dataset.accent = "windows";
}

/** Follow the settings for as long as the window lives. Called before anything is drawn. */
export function followLook(): void {
  document.documentElement.dataset.theme = prefs.theme;
  $effect.root(() => {
    $effect(() => showTheme(prefs.theme));
    $effect(() => showAccent(prefs.accent, prefs.windows.accentLight, prefs.windows.accentDark));
    $effect(() => {
      document.documentElement.lang = language();
    });
  });
}
