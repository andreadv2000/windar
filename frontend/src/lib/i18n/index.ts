/** Texts and dates in the user's language. Texts are looked up by their English words. */
import { type Locale, format as plainFormat } from "date-fns";
import { it as italian } from "date-fns/locale/it";
import { prefs } from "../prefs.svelte";
import type { Language } from "../types";
import { ITALIAN, ITALIAN_NOUNS } from "./it";
import { ITALIAN_GUIDES } from "./itGuides";
import { ITALIAN_MESSAGES } from "./itMessages";

export function language(): Language {
  return prefs.language === "system" ? prefs.windows.language : prefs.language;
}

function fill(words: string, values: readonly (string | number)[]): string {
  let next = 0;
  return words.replace(/\{(\d?)\}/g, (_, place: string) =>
    String(values[place ? Number(place) - 1 : next++] ?? ""),
  );
}

/**
 * `t("Settings")`, or t`Copied “${title}”`: looked up as "Copied “{}”". A translation takes the values in
 * the same order, or by number: "{2} of {1}". Words after a "|" only tell two meanings apart.
 */
export function t(text: string | TemplateStringsArray, ...values: (string | number)[]): string {
  const key = typeof text === "string" ? text : text.join("{}");
  const words = language() === "it" ? (ITALIAN[key] ?? ITALIAN_GUIDES[key] ?? key) : key;
  return fill(words.split("|")[0], values);
}

export type Noun = keyof typeof ITALIAN_NOUNS;

/** "1 event", "3 events". */
export function count(n: number, noun: Noun): string {
  if (language() === "it") return `${n} ${ITALIAN_NOUNS[noun][n === 1 ? 0 : 1]}`;
  if (n === 1) return `1 ${noun}`;
  return `${n} ${noun.endsWith("ory") ? `${noun.slice(0, -1)}ies` : `${noun}s`}`;
}

const escaped = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const PATTERNS = Object.entries(ITALIAN_MESSAGES)
  .filter(([key]) => key.includes("{}"))
  .map(([key, words]) => ({
    words,
    match: new RegExp(`^${key.split("{}").map(escaped).join("(.+?)")}$`, "s"),
  }));

/** A message made by Windar's Python side, which speaks English. Unknown ones stay as they are. */
export function message(text: string): string {
  if (language() !== "it") return text;
  const whole = ITALIAN_MESSAGES[text];
  if (whole) return whole;
  for (const { words, match } of PATTERNS) {
    const values = match.exec(text)?.slice(1);
    // What was said inside can be a message too: "Add “X” was not saved. No connection".
    if (values) return fill(words, values.map(message));
  }
  return text;
}

/** What went wrong, for the user. */
export function errorText(err: unknown): string {
  return message(err instanceof Error ? err.message : String(err));
}

// ---- dates ----

export type DateOrder = "dmy" | "mdy" | "ymd";

/** Day, month and year in the order of Windows, or the one chosen in Settings. */
export function dateOrder(): DateOrder {
  if (prefs.dateFormat !== "system") return prefs.dateFormat;
  const order = prefs.windows.shortDate
    .replace(/[^dMy]/g, "")
    .replace(/(.)\1+/g, "$1")
    .toLowerCase();
  return order === "dmy" || order === "ymd" ? order : "mdy";
}

/** `pattern`, written the American way ("EEE, MMM d, yyyy"), as this user writes dates. */
export function datePattern(pattern: string): string {
  const inItalian = language() === "it";
  const order = inItalian ? "dmy" : dateOrder(); // words have only one order in Italian
  let own = pattern;
  if (order === "dmy") own = own.replace(/(MMMM?) d(?:, (yyyy))?/, (_, m, y) => `d ${m}${y ? ` ${y}` : ""}`);
  if (order === "ymd") own = own.replace(/(MMMM?) d, yyyy/, "yyyy $1 d");
  return inItalian ? own.replace(/(E+), /, "$1 ") : own;
}

const LOCALES: Record<Language, Locale | undefined> = { en: undefined, it: italian };

/** Like date-fns' format, in the user's language and order. Starts with a capital, as in a heading. */
export function format(date: Date | number, pattern: string): string {
  const text = plainFormat(date, datePattern(pattern), { locale: LOCALES[language()] });
  return /^[EML]/.test(pattern) ? text.charAt(0).toUpperCase() + text.slice(1) : text;
}

/** The same inside a sentence: Italian writes days and months without a capital. */
export function formatInside(date: Date | number, pattern: string): string {
  const text = format(date, pattern);
  return language() === "it" ? text.toLowerCase() : text;
}

const SHORT: Record<DateOrder, string> = { dmy: "dd/MM/yyyy", mdy: "M/d/yyyy", ymd: "yyyy-MM-dd" };

/** The short date, in numbers: exactly as Windows writes it, unless another order was chosen. */
export function shortDate(date: Date | number): string {
  const windows = prefs.windows.shortDate;
  const own = prefs.dateFormat !== "system" || !/^[dMy\W]+$/.test(windows) || !/y/.test(windows);
  if (own) return plainFormat(date, SHORT[dateOrder()]);
  // Windows writes weekdays as d's, date-fns as E's.
  const pattern = windows
    .replace(/'([^']*)'/g, "$1")
    .replace(/d{3,4}/g, (d) => (d.length === 4 ? "EEEE" : "EEE"));
  return plainFormat(date, pattern, { locale: LOCALES[language()] });
}
