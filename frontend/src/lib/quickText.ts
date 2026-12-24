/**
 * Dates, times and more written in a title, in Italian or English: "pranzo domani alle 13 @ Da Mario",
 * "Team sync every Monday from 9 to 10". The words understood leave the title.
 */
import {
  addDays,
  addMinutes,
  addMonths,
  addWeeks,
  addYears,
  differenceInCalendarDays,
  format as isoFormat,
  isValid,
  parse,
  startOfDay,
} from "date-fns";
import { timeText } from "./dates";
import { type EventDraft, every, repeatLabel, type TaskDraft, WEEKDAYS, weekdayOf } from "./eventDraft";
import { dateOrder, format, t } from "./i18n";
import type { Priority, Repeat, Weekday } from "./types";

/** What was understood; what the text does not say is null. */
export interface QuickText {
  title: string;
  /** Local midnight of the first day. */
  day: Date | null;
  /** Of an all-day span: its last day. */
  lastDay: Date | null;
  /** Minutes after midnight. */
  start: number | null;
  /** Minutes after midnight of the first day: past 1440 on the next one. */
  end: number | null;
  repeat: Repeat | null;
  location: string | null;
  labels: string[];
  priority: Priority | null;
}

const DAY_MIN = 24 * 60;
const DEFAULT_LENGTH = 60;

const MONTHS = [
  "january|gennaio|jan|gen",
  "february|febbraio|feb",
  "march|marzo|mar",
  "april|aprile|apr",
  "may|maggio|mag",
  "june|giugno|jun|giu",
  "july|luglio|jul|lug",
  "august|agosto|aug|ago",
  "september|settembre|sept|sep|set",
  "october|ottobre|oct|ott",
  "november|novembre|nov",
  "december|dicembre|dec|dic",
];
const DAY_NAMES = [
  "monday|lunedì|lunedi",
  "tuesday|martedì|martedi",
  "wednesday|mercoledì|mercoledi",
  "thursday|giovedì|giovedi",
  "friday|venerdì|venerdi",
  "saturday|sabato",
  "sunday|domenica",
];
const NUMBERS: Record<string, number> = {
  a: 1,
  an: 1,
  un: 1,
  uno: 1,
  una: 1,
  one: 1,
  due: 2,
  two: 2,
  tre: 3,
  three: 3,
  quattro: 4,
  four: 4,
  cinque: 5,
  five: 5,
  sei: 6,
  six: 6,
  sette: 7,
  seven: 7,
  otto: 8,
  eight: 8,
  nove: 9,
  nine: 9,
  dieci: 10,
  ten: 10,
};

const MONTH = `(${MONTHS.join("|")})\\.?`;
const WEEKDAY = `(${DAY_NAMES.join("|")})`;
const NUMBER = `(\\d{1,3}|${Object.keys(NUMBERS).join("|")})`;
const PART = "(mattina|mattino|pomeriggio|sera|notte|morning|afternoon|evening|night)";
/** "9", "9:30", "9.30", "9pm", "9 e mezza". Four groups. */
const CLOCK =
  "(\\d{1,2})(?:[:.](\\d{2}))?(?:\\s*(am|pm|a\\.m\\.|p\\.m\\.))?(?:\\s+e\\s+(mezza|mezzo|un quarto|tre quarti))?";
const NOON = "(mezzogiorno|noon|mezzanotte|midnight)";

/** Whole words only; \b does not know accented letters. */
const words = (source: string) => new RegExp(`(?<![\\p{L}\\d])(?:${source})(?![\\p{L}\\d])`, "iu");

function indexIn(names: string[], name: string): number {
  return names.findIndex((n) => n.split("|").includes(name.toLowerCase()));
}

const amount = (text: string): number => NUMBERS[text.toLowerCase()] ?? Number(text);

/** A clock time in minutes; `sure` when it can only mean that one. Null: there is no such time. */
function clock(hour: string, minute = "", half = "", extra = ""): { at: number; sure: boolean } | null {
  let h = Number(hour);
  let m = Number(minute || 0);
  if (extra) m = extra.startsWith("mezz") ? 30 : extra === "un quarto" ? 15 : 45;
  const mark = half.toLowerCase().charAt(0);
  if (h > 24 || m > 59 || (mark && (h < 1 || h > 12))) return null;
  if (mark) h = (h % 12) + (mark === "p" ? 12 : 0);
  return { at: h * 60 + m, sure: mark !== "" || h > 12 || h === 0 || hour.startsWith("0") };
}

type PartOfDay = "morning" | "afternoon" | "evening";

function partOf(word: string): PartOfDay {
  if (/^(mattin|morning)/i.test(word)) return "morning";
  return /^(pomeriggio|afternoon)/i.test(word) ? "afternoon" : "evening";
}
const PART_START: Record<PartOfDay, number> = { morning: 9 * 60, afternoon: 15 * 60, evening: 20 * 60 };

/** Reads and removes, piece by piece. */
class Reader {
  day: Date | null = null;
  lastDay: Date | null = null;
  start: number | null = null;
  end: number | null = null;
  length: number | null = null;
  days: number | null = null;
  repeat: Repeat | null = null;
  priority: Priority | null = null;
  part: PartOfDay | null = null;
  private sure = false;
  private readonly today: Date;

  constructor(
    public text: string,
    private readonly now: Date,
  ) {
    this.today = startOfDay(now);
  }

  /** The first match of `source` that `use` accepts leaves the text. */
  take(source: string, use: (groups: string[]) => boolean): boolean {
    const found = words(source).exec(this.text);
    if (!found || !use(found.slice(1).map((g) => g ?? ""))) return false;
    this.text = `${this.text.slice(0, found.index)} ${this.text.slice(found.index + found[0].length)}`;
    return true;
  }

  private on(day: Date | null): boolean {
    if (!day || !isValid(day)) return false;
    this.day = day;
    return true;
  }

  /** The next `weekday` (0 = Monday) after today. */
  private next(weekday: number): Date {
    const ahead = (weekday - ((this.today.getDay() + 6) % 7) + 7) % 7;
    return addDays(this.today, ahead || 7);
  }

  /** That day of this year, or of the next one when it has passed. */
  private date(day: string, month: number, year = ""): Date | null {
    const d = Number(day);
    const make = (y: number) => {
      const made = new Date(y, month, d);
      return made.getMonth() === month && made.getDate() === d ? made : null;
    };
    if (month < 0 || month > 11) return null;
    if (year) return make(year.length === 2 ? 2000 + Number(year) : Number(year));
    const made = make(this.today.getFullYear());
    return made && made < this.today ? make(this.today.getFullYear() + 1) : made;
  }

  repetition(): void {
    const start = "(?:ogni|every|tutti i|tutte le)";
    const units = {
      giorn: "daily",
      day: "daily",
      settiman: "weekly",
      week: "weekly",
      mes: "monthly",
      month: "monthly",
      ann: "yearly",
      year: "yearly",
    } as const;
    const list = `${WEEKDAY}((?:\\s*(?:,|e|and|&)\\s*(?:il\\s+)?(?:${DAY_NAMES.join("|")}))*)`;
    this.take(
      "every weekday|on weekdays|(?:ogni giorno|nei giorni) (?:feriale|feriali|lavorativo|lavorativi)",
      () => {
        this.repeat = { ...every("weekly"), days: WEEKDAYS.slice(0, 5) };
        const day = this.today.getDay();
        return this.on(day === 6 ? addDays(this.today, 2) : day === 0 ? addDays(this.today, 1) : this.today);
      },
    ) ||
      this.take(`${start}\\s+${list}`, ([first, more]) => {
        const names = [first, ...more.split(/,|\se\s|\sand\s|&/i)].map((n) =>
          n.trim().replace(/^il\s+/i, ""),
        );
        const days = names.filter(Boolean).map((n) => indexIn(DAY_NAMES, n));
        this.repeat = { ...every("weekly"), days: WEEKDAYS.filter((_, i) => days.includes(i)) };
        return this.on(days.map((d) => this.next(d)).sort((a, b) => a.getTime() - b.getTime())[0]);
      }) ||
      this.take(
        `${start}\\s+(?:(\\d{1,2}|other|due|tre)\\s+)?(giorn|day|settiman|week|mes|month|ann|year)(?:[oieas]|s)?`,
        ([n, unit]) => {
          const interval = n === "" ? 1 : n.toLowerCase() === "other" ? 2 : amount(n);
          this.repeat = { ...every(units[unit.toLowerCase() as keyof typeof units]), interval };
          return interval > 0;
        },
      );
  }

  /** Days, with "in the evening" when it follows one. */
  date_(): void {
    const part = `(?:\\s+(?:nel\\s+|di\\s+)?${PART})?`;
    const setPart = (word: string) => {
      if (word) this.part = partOf(word);
      return true;
    };
    this.span() ||
      this.take(
        `(dopodomani|the day after tomorrow|day after tomorrow)${part}`,
        ([, p]) => this.on(addDays(this.today, 2)) && setPart(p),
      ) ||
      this.take(`(domani|tomorrow)${part}`, ([, p]) => this.on(addDays(this.today, 1)) && setPart(p)) ||
      this.take(
        "(stasera|stanotte|tonight|stamattina|stamani|questa mattina|questo pomeriggio|questa sera|this (?:morning|afternoon|evening))",
        ([w]) => {
          this.part = /matt|mani|morning/i.test(w)
            ? "morning"
            : /pomeriggio|afternoon/i.test(w)
              ? "afternoon"
              : "evening";
          return this.on(this.today);
        },
      ) ||
      this.take(`(oggi|today)${part}`, ([, p]) => this.on(this.today) && setPart(p)) ||
      this.take(
        `(?:tra|fra|in|within)\\s+${NUMBER}\\s+(giorn[oi]|days?|settiman[ae]|weeks?|mes[ei]|months?|ann[oi]|years?)`,
        ([n, unit]) => {
          const add = /^(giorn|day)/i.test(unit)
            ? addDays
            : /^(sett|week)/i.test(unit)
              ? addWeeks
              : /^(mes|month)/i.test(unit)
                ? addMonths
                : addYears;
          return this.on(add(this.today, amount(n)));
        },
      ) ||
      this.take(`(?:tra|fra|in)\\s+${NUMBER}\\s+(or[ae]|hours?|minut[oi]|minutes?|mins?)`, ([n, unit]) => {
        const at = addMinutes(this.now, amount(n) * (/^(or|hour)/i.test(unit) ? 60 : 1));
        this.start = at.getHours() * 60 + at.getMinutes();
        this.sure = true;
        return this.on(startOfDay(at));
      }) ||
      this.take("(\\d{4})-(\\d{2})-(\\d{2})", ([y, m, d]) => this.on(this.date(d, Number(m) - 1, y))) ||
      this.take(
        `(?:il\\s+|l['’]\\s*|on\\s+)?(?:the\\s+)?(\\d{1,2})(?:st|nd|rd|th|°|º)?\\s+(?:of\\s+)?${MONTH}(?:,?\\s+(\\d{4}))?`,
        ([d, m, y]) => this.on(this.date(d, indexIn(MONTHS, m), y)),
      ) ||
      this.take(
        `(?:on\\s+)?${MONTH}\\s+(\\d{1,2})(?:st|nd|rd|th)?(?:,?\\s+(\\d{4}))?(?!\\s*:)`,
        ([m, d, y]) => this.on(this.date(d, indexIn(MONTHS, m), y)),
      ) ||
      this.take("(?:il\\s+|on\\s+)?(\\d{1,2})[/](\\d{1,2})(?:[/](\\d{4}|\\d{2}))?", ([a, b, y]) =>
        this.on(dateOrder() === "mdy" ? this.date(b, Number(a) - 1, y) : this.date(a, Number(b) - 1, y)),
      ) ||
      this.take(
        `(?:(?:on|next|this|il|la|di|questo|questa|prossimo|prossima)\\s+)*${WEEKDAY}(?:\\s+(?:prossimo|prossima))?${part}`,
        ([w, p]) => this.on(this.next(indexIn(DAY_NAMES, w))) && setPart(p),
      ) ||
      this.take("(?:il|on the)\\s+(\\d{1,2})(?:st|nd|rd|th)?(?!\\s*[:.]\\d)", ([d]) => {
        for (let ahead = 0; ahead < 3; ahead++) {
          const month = new Date(this.today.getFullYear(), this.today.getMonth() + ahead, 1);
          const day = new Date(month.getFullYear(), month.getMonth(), Number(d));
          if (Number(d) > 0 && day.getMonth() === month.getMonth() && day >= this.today) return this.on(day);
        }
        return false;
      });
  }

  /** Several whole days: "dal 5 al 9 gennaio", "Jan 5 to 9". */
  private span(): boolean {
    const between = (from: Date | null, to: Date | null) => {
      if (!from || !to) return false;
      const last = to < from ? addYears(to, 1) : to;
      if (differenceInCalendarDays(last, from) > 366) return false;
      this.lastDay = last;
      return this.on(from);
    };
    return (
      this.take(
        `dal(?:l['’])?\\s*(\\d{1,2})(?:\\s+${MONTH})?\\s+al(?:l['’])?\\s*(\\d{1,2})\\s+${MONTH}(?:\\s+(\\d{4}))?`,
        ([a, m, b, n, y]) => {
          const to = this.date(b, indexIn(MONTHS, n), y);
          const month = indexIn(MONTHS, m || n);
          if (!to) return false;
          const from = new Date(to.getFullYear() - (month > to.getMonth() ? 1 : 0), month, Number(a));
          return between(from, to);
        },
      ) ||
      this.take(
        `(?:from\\s+)?${MONTH}\\s+(\\d{1,2})(?:st|nd|rd|th)?\\s*(?:-|–|to|until)\\s*(?:${MONTH}\\s+)?(\\d{1,2})(?:st|nd|rd|th)?(?:,?\\s+(\\d{4}))?(?!\\s*(?::|am|pm))`,
        ([m, a, n, b, y]) => {
          const from = this.date(a, indexIn(MONTHS, m), y);
          const month = indexIn(MONTHS, n || m);
          return between(from, from && new Date(from.getFullYear(), month, Number(b)));
        },
      )
    );
  }

  time(): void {
    // "di sera", "in the evening": which half of the day an hour is in.
    this.take(`(?:di|della|del|al|alla|in the|at)\\s+${PART}`, ([p]) => {
      this.part = partOf(p);
      return true;
    });
    const range = (g: string[]): boolean => {
      const from = clock(g[0], g[1], g[2] || g[6], g[3]);
      const to = clock(g[4], g[5], g[6], g[7]);
      if (!from || !to) return false;
      let start = from.at;
      // "11 to 1pm": the start is before noon.
      if (!g[2] && g[6] && start > to.at) start -= 12 * 60;
      this.start = Math.max(0, start);
      this.end = to.at;
      this.sure = from.sure || g[2] !== "" || g[6] !== "";
      return true;
    };
    this.take(
      `(?:dalle|dall['’]|tra le|fra le|from|between)\\s*(?:ore\\s+)?${CLOCK}\\s*(?:-|–|alle|all['’]|e le|to|until|till|and)\\s*${CLOCK}`,
      range,
    ) ||
      this.take(`(?:alle|ore|at)?\\s*${CLOCK}\\s*(?:-|–)\\s*${CLOCK}`, (g) =>
        g[1] || g[2] || g[5] || g[6] ? range(g) : false,
      ) ||
      this.take(`(?:alle|all['’]|a|at|ore|h|dalle|from)\\s*(?:ore\\s+)?${NOON}`, ([w]) => this.noon(w)) ||
      this.take(NOON, ([w]) => this.noon(w)) ||
      this.take(`(?:alle ore|alle|all['’]|ore|h|at|dalle|from)\\s*(una|${CLOCK})(?:\\s*o['’]clock)?`, (g) =>
        this.at(/^una$/i.test(g[0]) ? ["1", "", "", ""] : g.slice(1)),
      ) ||
      this.take("(\\d{1,2})(?:[:.](\\d{2}))?\\s*(am|pm|a\\.m\\.|p\\.m\\.)", (g) => this.at(g)) ||
      this.take("(\\d{1,2}):(\\d{2})", (g) => this.at(g));
    if (this.start === null) return;
    if (this.end === null)
      this.take(`(?:fino alle|fino all['’]|until|till|to)\\s*${CLOCK}`, (g) => {
        const to = clock(g[0], g[1], g[2], g[3]);
        if (to) this.end = to.at;
        return to !== null;
      });
    this.settle();
  }

  private noon(word: string): boolean {
    this.start = /^(mezzogiorno|noon)$/i.test(word) ? 12 * 60 : 0;
    this.sure = true;
    return true;
  }

  private at([hour, minute, half, extra]: string[]): boolean {
    const time = clock(hour, minute, half, extra);
    if (!time) return false;
    this.start = time.at;
    this.sure = time.sure;
    return true;
  }

  /** "at 3" is in the afternoon, unless it is said to be in the morning. */
  private settle(): void {
    if (this.start === null) return;
    const half = 12 * 60;
    const late = this.part === "afternoon" || this.part === "evening";
    if (!this.sure && this.start < half && (late || (this.part === null && this.start < 7 * 60))) {
      this.start += half;
      if (this.end !== null && this.end < half) this.end += half;
    }
    this.start %= DAY_MIN;
    if (this.end !== null && this.end <= this.start) {
      // "from 9 to 5"; else it ends on the next day.
      this.end += this.end + half > this.start && this.end < half ? half : DAY_MIN;
    }
  }

  duration(): void {
    const hours = "(?:or[ae]|hours?|hrs?|h)";
    this.take(`(?:per|for)\\s+(?:mezz['’]\\s?ora|half an hour)`, () => this.lasts(30)) ||
      this.take(`(?:per|for)\\s+(?:un['’]\\s?ora|an hour)(\\s+e\\s+mezz[ao]|\\s+and a half)?`, ([half]) =>
        this.lasts(half ? 90 : 60),
      ) ||
      this.take(
        `(?:per|for)\\s+${NUMBER}\\s*${hours}(?:\\s*(?:e|and)?\\s*(\\d{1,2}|mezz[ao]|a half)(?:\\s*(?:min\\w*|m))?)?`,
        ([n, rest]) => this.lasts(amount(n) * 60 + (/^(mezz|a half)/i.test(rest) ? 30 : Number(rest || 0))),
      ) ||
      this.take(`(?:per|for)\\s+(\\d+)[.,]5\\s*${hours}`, ([n]) => this.lasts(Number(n) * 60 + 30)) ||
      this.take(`(?:per|for)\\s+${NUMBER}\\s*(?:minut[oi]|minutes?|mins?|m)`, ([n]) =>
        this.lasts(amount(n)),
      ) ||
      this.take(`(?:per|for)\\s+${NUMBER}\\s+(giorn[oi]|days?|settiman[ae]|weeks?)`, ([n, unit]) => {
        this.days = amount(n) * (/^(sett|week)/i.test(unit) ? 7 : 1);
        return this.days > 0;
      });
  }

  private lasts(minutes: number): boolean {
    this.length = minutes;
    return minutes > 0 && minutes <= DAY_MIN;
  }
}

/** The title without the small words left around what was taken out. */
function tidy(text: string): string {
  const small = "on|at|the|from|il|la|alle|dalle|di|a|per|for|e|and|del";
  let title = text.replace(/\s+/g, " ").trim();
  for (let before = ""; before !== title; ) {
    before = title;
    title = title
      .replace(new RegExp(`\\s+(?:${small})$`, "i"), "")
      .replace(/^[\s,;:–-]+|[\s,;:–-]+$/g, "")
      .trim();
  }
  return title;
}

/** What `text` says besides a title, or null when it is only a title. */
export function readQuick(text: string, now: Date, kind: "event" | "task"): QuickText | null {
  const r = new Reader(text, now);
  const labels: string[] = [];
  if (kind === "task") {
    r.take("p([1-4])", ([p]) => {
      r.priority = (5 - Number(p)) as Priority;
      return true;
    });
    r.text = r.text.replace(/(^|\s)@([\p{L}\d_-]+)/gu, (_, space: string, label: string) => {
      labels.push(label);
      return space;
    });
  }
  r.duration();
  r.repetition();
  r.date_();
  r.time();

  let location: string | null = null;
  if (kind === "event") {
    const place = /(?:^|\s)(?:@\s*|presso\s+)(\S.*)$/iu.exec(r.text);
    if (place) {
      location = tidy(place[1]) || null;
      r.text = r.text.slice(0, place.index);
    }
  }
  const title = tidy(r.text);
  // "Tomorrow evening" with no hour is still a time.
  const start = r.start ?? (r.part && r.day ? PART_START[r.part] : null);
  const day = r.day;
  const understood = day || start !== null || r.repeat || location || labels.length || r.priority || r.days;
  if (!title || !understood) return null;
  return {
    title: title.charAt(0).toUpperCase() + title.slice(1),
    day,
    lastDay: r.lastDay ?? (day && r.days ? addDays(day, r.days - 1) : null),
    start,
    end: start === null ? null : (r.end ?? start + (r.length ?? DEFAULT_LENGTH)),
    repeat: r.repeat,
    location,
    labels,
    priority: r.priority,
  };
}

const DATE = "yyyy-MM-dd";
const clockText = (minutes: number) =>
  isoFormat(addMinutes(new Date(2000, 0, 1), minutes % DAY_MIN), "HH:mm");

/** The day meant: the one written, else the one the form has. */
function dayOf(quick: QuickText, date: string, now: Date): Date {
  const shown = parse(date, DATE, new Date());
  return quick.day ?? (isValid(shown) ? shown : startOfDay(now));
}

/** What changes in the event form. */
export function quickEvent(draft: EventDraft, quick: QuickText, now: Date): Partial<EventDraft> {
  const changes: Partial<EventDraft> = { title: quick.title };
  if (quick.location) changes.location = quick.location;
  if (quick.repeat) changes.recurrence = quick.repeat;
  const first = dayOf(quick, draft.startDate, now);
  const startDate = isoFormat(first, DATE);
  if (quick.start !== null && quick.end !== null)
    return {
      ...changes,
      allDay: false,
      startDate,
      startTime: clockText(quick.start),
      endDate: isoFormat(addDays(first, Math.floor(quick.end / DAY_MIN)), DATE),
      endTime: clockText(quick.end),
    };
  if (quick.day)
    return { ...changes, allDay: true, startDate, endDate: isoFormat(quick.lastDay ?? first, DATE) };
  return changes;
}

/** The repetition in the words Todoist knows. */
function todoistRepeat(repeat: Repeat): string {
  const n = repeat.interval > 1 ? `${repeat.interval} ` : "";
  if (repeat.days.length === 5 && !repeat.days.includes("SA") && !repeat.days.includes("SU"))
    return "every weekday";
  if (repeat.days.length) {
    const names: Record<Weekday, string> = {
      MO: "mon",
      TU: "tue",
      WE: "wed",
      TH: "thu",
      FR: "fri",
      SA: "sat",
      SU: "sun",
    };
    return `every ${repeat.days.map((d) => names[d]).join(", ")}`;
  }
  const unit = { daily: "day", weekly: "week", monthly: "month", yearly: "year" }[repeat.freq];
  return `every ${n}${unit}${n ? "s" : ""}`;
}

/** What changes in the task form. */
export function quickTask(draft: TaskDraft, quick: QuickText, now: Date): Partial<TaskDraft> {
  const changes: Partial<TaskDraft> = { title: quick.title };
  if (quick.day || quick.start !== null || quick.repeat)
    changes.date = isoFormat(dayOf(quick, draft.date, now), DATE);
  if (quick.start !== null) changes.time = clockText(quick.start);
  if (quick.repeat) changes.repeat = todoistRepeat(quick.repeat);
  if (quick.priority) changes.priority = quick.priority;
  if (quick.labels.length) changes.labels = [...new Set([...draft.labels, ...quick.labels])];
  return changes;
}

/** What was understood, in one line: "Fri, Dec 25 · 1:00 PM – 2:00 PM · Da Mario". */
export function quickSummary(quick: QuickText, kind: "event" | "task"): string {
  const parts: string[] = [];
  if (quick.day && !(quick.repeat && quick.start === null && !quick.repeat.days.length))
    parts.push(
      quick.lastDay && quick.lastDay > quick.day
        ? `${format(quick.day, "EEE, MMM d")} – ${format(quick.lastDay, "EEE, MMM d")}`
        : format(quick.day, "EEE, MMM d"),
    );
  if (quick.start !== null && quick.end !== null) {
    const text = (minutes: number) => timeText(addMinutes(new Date(2000, 0, 1), minutes % DAY_MIN));
    parts.push(kind === "task" ? text(quick.start) : `${text(quick.start)} – ${text(quick.end)}`);
  } else if (quick.day && kind === "event") parts.push(t("All day"));
  if (quick.repeat) {
    // The day it starts on goes without saying.
    const only = quick.day && quick.repeat.days.length === 1 && quick.repeat.days[0] === weekdayOf(quick.day);
    parts.push(
      repeatLabel(
        only ? { ...quick.repeat, days: [] } : quick.repeat,
        isoFormat(quick.day ?? new Date(), DATE),
      ),
    );
  }
  if (quick.location) parts.push(quick.location);
  if (quick.priority && quick.priority > 1) parts.push("!".repeat(quick.priority - 1));
  parts.push(...quick.labels.map((label) => `@${label}`));
  return parts.join(" · ");
}
