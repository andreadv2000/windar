/// <reference types="node" />
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { repeatLabel } from "../eventDraft";
import { DEFAULT_SETTINGS, prefs } from "../prefs.svelte";
import { ACCOUNT_GUIDES, LINK_COLORS, ONE_CLICK_GUIDES, SERVICES } from "../serviceGuides";
import { count, dateOrder, errorText, format, formatInside, message, shortDate, t } from ".";
import { ITALIAN } from "./it";
import { ITALIAN_GUIDES } from "./itGuides";
import { ITALIAN_MESSAGES } from "./itMessages";

const day = new Date(2026, 11, 22, 15, 30);

function windows(changes: Partial<typeof prefs.windows>): void {
  prefs.windows = { ...prefs.windows, ...changes };
}

afterEach(() => {
  Object.assign(prefs, structuredClone(DEFAULT_SETTINGS));
});

function sources(folder: string): string[] {
  return readdirSync(folder, { withFileTypes: true }).flatMap((f) => {
    const path = join(folder, f.name);
    if (f.isDirectory()) return f.name === "i18n" ? [] : sources(path);
    return /\.(svelte|ts)$/.test(f.name) && !f.name.endsWith(".test.ts") ? [readFileSync(path, "utf8")] : [];
  });
}

/** The texts given to t(), t`` and to the guides. */
function used(): Set<string> {
  const texts = new Set<string>();
  for (const code of sources("src")) {
    for (const [, literal] of code.matchAll(/\bt\(\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')/g))
      texts.add(literal.startsWith("'") ? literal.slice(1, -1) : JSON.parse(literal));
    // Values can hold braces and quotes of their own: count them.
    for (const { index } of code.matchAll(/\bt`/g)) {
      let text = "";
      for (let i = index + 2; code[i] !== "`"; i++) {
        if (code.startsWith("${", i)) {
          let open = 1;
          for (i += 2; open; i++) open += code[i] === "{" ? 1 : code[i] === "}" ? -1 : 0;
          i--;
          text += "{}";
        } else text += code[i];
      }
      texts.add(text);
    }
  }
  for (const s of [SERVICES, ACCOUNT_GUIDES, ONE_CLICK_GUIDES].flatMap((g) => Object.values(g))) {
    const said = [s.heading, s.kind, s.leaving, s.intro, ...s.need, ...s.access, s.help.label];
    for (const { problem, fix } of s.trouble) said.push(fix, ...(/ /.test(problem) ? [problem] : []));
    for (const step of s.steps)
      said.push(step.title, ...step.text, ...(step.links ?? []).map((l) => l.label));
    for (const text of said) texts.add(text);
  }
  for (const { name } of LINK_COLORS) texts.add(name);
  return texts;
}

/** The same in both languages. */
const NAMES = new Set(["Ctrl", "Alt", "Win", "Google Calendar API", "Google Drive API", "Google Calendar"]);

describe("the Italian texts", () => {
  it("cover everything that is shown", () => {
    const missing = [...used()].filter((x) => !(x in ITALIAN) && !(x in ITALIAN_GUIDES) && !NAMES.has(x));
    expect(missing).toEqual([]);
  });

  it("take the values of the English ones", () => {
    const holes = (text: string) => (text.match(/\{\d?\}/g) ?? []).length;
    for (const [key, words] of Object.entries({ ...ITALIAN, ...ITALIAN_GUIDES }))
      expect([key, holes(words)]).toEqual([key, holes(key)]);
    for (const [key, words] of Object.entries(ITALIAN_MESSAGES))
      expect(holes(words)).toBeLessThanOrEqual(holes(key));
  });

  it("are used when chosen, or when Windows is in Italian", () => {
    expect(t("Settings")).toBe("Settings");
    prefs.language = "it";
    expect(t("Settings")).toBe("Impostazioni");
    expect(t`Copied “${"$& {}"}”`).toBe("Copiato “$& {}”");
    expect(t("None|priority")).toBe("Nessuna");
    expect([count(1, "week"), count(2, "week")]).toEqual(["1 settimana", "2 settimane"]);
    prefs.language = "system";
    windows({ language: "it" });
    expect(t("Settings")).toBe("Impostazioni");
    prefs.language = "en";
    expect(t("None|priority")).toBe("None");
  });
});

describe("messages from Python", () => {
  it("are translated with what they contain", () => {
    prefs.language = "it";
    expect(message("Add “Gym”")).toBe("Aggiunta di “Gym”");
    expect(message("Add “Gym” was not saved. No connection to Todoist: try again later.")).toBe(
      "Aggiunta di “Gym”: non salvata. Nessuna connessione a Todoist: riprova più tardi.",
    );
    expect(errorText(new Error("Ctrl+Alt+N is already used by another program"))).toBe(
      "Ctrl+Alt+N è già usato da un altro programma",
    );
    expect(message("something new")).toBe("something new");
  });

  it("stay as they are in English", () => {
    expect(message("Add “Gym”")).toBe("Add “Gym”");
  });
});

describe("dates", () => {
  it("follow the order of Windows", () => {
    expect(dateOrder()).toBe("mdy");
    expect([format(day, "EEE, MMM d, yyyy"), shortDate(day)]).toEqual(["Tue, Dec 22, 2026", "12/22/2026"]);
    windows({ shortDate: "dd.MM.yyyy" });
    expect([format(day, "EEE, MMM d, yyyy"), shortDate(day)]).toEqual(["Tue, 22 Dec 2026", "22.12.2026"]);
    windows({ shortDate: "yyyy-MM-dd" });
    expect([format(day, "MMM d, yyyy"), shortDate(day)]).toEqual(["2026 Dec 22", "2026-12-22"]);
    windows({ shortDate: "ddd d/M/yy" });
    expect(shortDate(day)).toBe("Tue 22/12/26");
  });

  it("follow the one chosen in Settings", () => {
    prefs.dateFormat = "dmy";
    expect([format(day, "EEEE, MMMM d"), shortDate(day)]).toEqual(["Tuesday, 22 December", "22/12/2026"]);
  });

  it("are written the Italian way", () => {
    prefs.language = "it";
    expect(format(day, "EEEE, MMMM d, yyyy")).toBe("Martedì 22 dicembre 2026");
    expect(format(day, "MMMM yyyy")).toBe("Dicembre 2026");
    expect(formatInside(day, "EEEE")).toBe("martedì");
    expect(format(day, "yyyy-MM-dd")).toBe("2026-12-22");
  });

  it("say how something repeats", () => {
    prefs.language = "it";
    const every = { interval: 2, days: [], onWeekday: false, until: null, count: null };
    expect(repeatLabel({ ...every, freq: "weekly", days: ["MO", "TH"], count: 3 }, "2026-12-22")).toBe(
      "Ogni 2 settimane: lun, gio, 3 volte",
    );
    expect(repeatLabel({ ...every, freq: "monthly", interval: 1, onWeekday: true }, "2026-12-27")).toBe(
      "Ogni mese, la quarta domenica",
    );
  });
});

it("makes the English plural of nouns in -y", () => {
  prefs.language = "en";
  expect([count(1, "repository"), count(2, "repository"), count(2, "day")]).toEqual([
    "1 repository",
    "2 repositories",
    "2 days",
  ]);
});
