<script lang="ts">
import { format as plainFormat } from "date-fns";
import type { Snippet } from "svelte";
import { VIEW_LABELS, VIEW_MODES } from "../../calendarView";
import { timeText } from "../../dates";
import { sampleDay } from "../../eventDraft";
import { count, errorText, format, shortDate, t } from "../../i18n";
import { changeSettings, newEventCalendar, prefs } from "../../prefs.svelte";
import { themeOptions } from "../../themeOptions";
import type { Calendar, CalendarEvent, DataSource, Settings } from "../../types";
import Segmented from "./Segmented.svelte";
import Select from "./Select.svelte";
import SettingsPreview from "./SettingsPreview.svelte";
import ShortcutField from "./ShortcutField.svelte";
import TimeZoneSelect from "./TimeZoneSelect.svelte";

/** "Settings", in place of the calendar. Every change is saved and used at once. */
interface Props {
  source: DataSource;
  today: Date;
  /** For the previews. */
  events: CalendarEvent[];
  /** The calendars new events can go to. */
  calendars: Calendar[];
}

let { source, today, events, calendars }: Props = $props();

let error = $state<string | null>(null);

const THEME_HINTS = $derived({
  light: t("Always light"),
  system: t("Follows Windows"),
  dark: t("Always dark"),
});
/** Written in the languages themselves. */
const LANGUAGES = { en: "English", it: "Italiano" };
/** A day whose number cannot be a month. */
const sample = $derived(new Date(today.getFullYear(), 11, 23));
const ZOOMS = [0.8, 0.9, 1, 1.1, 1.25, 1.5];
const ALERTS = [0, 5, 10, 15, 30, 60];
const REFRESHES = [1, 5, 15, 30, 60];

const calendarId = $derived(newEventCalendar(calendars)?.id ?? "");

/** The usual choices, and the present one when config.toml holds another. */
const withPresent = (choices: number[], present: number) =>
  [...new Set([...choices, present])].sort((a, b) => a - b);

function minutes(n: number): string {
  return n % 60 === 0 && n > 0 ? count(n / 60, "hour") : count(n, "minute");
}

async function change(changes: Partial<Settings>): Promise<void> {
  error = null;
  try {
    await changeSettings(source, changes);
  } catch (err) {
    error = t`Not saved. ${errorText(err)}`;
  }
}

function openFolder(name: "settings" | "logs"): void {
  error = null;
  source.openFolder(name).catch((err: unknown) => (error = errorText(err)));
}
</script>

{#snippet row(name: string, hint: string, control: Snippet)}
  <div class="row">
    <div class="text"><span class="name">{name}</span><span class="hint">{hint}</span></div>
    {@render control()}
  </div>
{/snippet}

{#snippet onOff(label: string, on: boolean, flip: () => void)}
  <button class="switch" role="switch" aria-checked={on} aria-label={label} onclick={flip}>
    <span class="track"><span class="knob"></span></span>
  </button>
{/snippet}

{#snippet theme()}
  <Segmented label={t("Theme")} width={300} value={prefs.theme} options={themeOptions()} onpick={(theme) => change({ theme })} />
{/snippet}
{#snippet taskbar()}
  {@render onOff(t("Update the taskbar too"), prefs.refreshTaskbar, () => change({ refreshTaskbar: !prefs.refreshTaskbar }))}
{/snippet}
{#snippet accent()}
  <Segmented
    label={t("Accent color")}
    width={200}
    value={prefs.accent}
    options={[
      { value: "windar", label: "Windar" },
      { value: "windows", label: "Windows" },
    ]}
    onpick={(accent) => change({ accent })}
  />
{/snippet}
{#snippet languages()}
  <Segmented
    label={t("Language")}
    width={290}
    value={prefs.language}
    options={[
      { value: "system", label: t("System") },
      { value: "en", label: LANGUAGES.en },
      { value: "it", label: LANGUAGES.it },
    ]}
    onpick={(language) => change({ language })}
  />
{/snippet}
{#snippet dates()}
  <Select
    label={t("Date format")}
    value={prefs.dateFormat}
    options={[
      { value: "system", label: t("As in Windows") },
      { value: "dmy", label: plainFormat(sample, "dd/MM/yyyy") },
      { value: "mdy", label: plainFormat(sample, "M/d/yyyy") },
      { value: "ymd", label: plainFormat(sample, "yyyy-MM-dd") },
    ]}
    onpick={(dateFormat) => change({ dateFormat })}
  />
{/snippet}
{#snippet week()}
  <Segmented
    label={t("Week starts on")}
    width={290}
    value={prefs.weekStart}
    options={[
      { value: "system", label: t("System") },
      { value: "monday", label: format(sampleDay("MO"), "EEE") },
      { value: "sunday", label: format(sampleDay("SU"), "EEE") },
      { value: "saturday", label: format(sampleDay("SA"), "EEE") },
    ]}
    onpick={(weekStart) => change({ weekStart })}
  />
{/snippet}
{#snippet clock()}
  <Segmented
    label={t("Time format")}
    width={220}
    value={prefs.timeFormat}
    options={[
      { value: "system", label: t("System") },
      { value: "12h", label: "12 h" },
      { value: "24h", label: "24 h" },
    ]}
    onpick={(timeFormat) => change({ timeFormat })}
  />
{/snippet}
{#snippet shortcut()}
  <ShortcutField
    label={t("New event from anywhere")}
    value={prefs.newEventShortcut}
    onchange={(newEventShortcut) => change({ newEventShortcut })}
  />
{/snippet}
{#snippet view()}
  <Select
    label={t("Opening view")}
    value={prefs.openingView}
    options={VIEW_MODES.map((value) => ({ value, label: t(VIEW_LABELS[value]) }))}
    onpick={(openingView) => change({ openingView })}
  />
{/snippet}
{#snippet weekNumbers()}
  {@render onOff(t("Week numbers"), prefs.weekNumbers, () => change({ weekNumbers: !prefs.weekNumbers }))}
{/snippet}
{#snippet secondZone()}
  <TimeZoneSelect
    label={t("Second time zone")}
    value={prefs.secondTimeZone}
    onpick={(secondTimeZone) => change({ secondTimeZone })}
  />
{/snippet}
{#snippet topBar()}
  <Segmented
    label={t("Top bar")}
    width={290}
    value={prefs.topBar}
    options={[
      { value: "full", label: t("Full screen") },
      { value: "standard", label: t("Standard") },
      { value: "narrow", label: t("Narrow") },
    ]}
    onpick={(topBar) => change({ topBar })}
  />
{/snippet}
{#snippet calendar()}
  <Select
    label={t("Default calendar")}
    value={calendarId}
    options={calendars.map((c) => ({ value: c.id, label: c.name, color: c.color }))}
    onpick={(defaultCalendar) => change({ defaultCalendar })}
  />
{/snippet}
{#snippet reminder()}
  <Select
    label={t("Default reminder")}
    value={prefs.defaultAlertMinutes}
    options={withPresent(ALERTS, prefs.defaultAlertMinutes).map((value) => ({
      value,
      label: value === 0 ? t("When it starts") : t`${minutes(value)} before`,
    }))}
    onpick={(defaultAlertMinutes) => change({ defaultAlertMinutes })}
  />
{/snippet}
{#snippet size()}
  <Segmented
    label={t("Widget size")}
    width={264}
    value={prefs.zoom}
    options={ZOOMS.map((value) => ({ value, label: `${Math.round(value * 100)}%` }))}
    onpick={(zoom) => change({ zoom })}
  />
{/snippet}
{#snippet edge()}
  {@render onOff(t("Hide at the screen edge"), prefs.edgeHide, () => change({ edgeHide: !prefs.edgeHide }))}
{/snippet}
{#snippet startup()}
  {@render onOff(t("Start with Windows"), prefs.autostart, () => change({ autostart: !prefs.autostart }))}
{/snippet}
{#snippet refresh()}
  <Select
    label={t("Refresh every")}
    value={prefs.refreshMinutes}
    options={withPresent(REFRESHES, prefs.refreshMinutes).map((value) => ({ value, label: minutes(value) }))}
    onpick={(refreshMinutes) => change({ refreshMinutes })}
  />
{/snippet}
{#snippet files()}
  <div class="links">
    <button class="link" onclick={() => openFolder("settings")}>{t("Settings folder")}</button>
    <button class="link" onclick={() => openFolder("logs")}>{t("Log")}</button>
  </div>
{/snippet}

<div class="page">
  {#if error}<p class="error" role="alert">{error}</p>{/if}
  <div class="columns">
    <div class="groups">
      <section aria-labelledby="s-appearance">
        <h2 id="s-appearance">{t("Appearance")}</h2>
        {@render row(t("Theme"), THEME_HINTS[prefs.theme], theme)}
        {@render row(t("Update the taskbar too"), t("When you choose a theme, the taskbar disappears for a few seconds and open folders close"), taskbar)}
        {@render row(t("Accent color"), prefs.accent === "windows" ? t("The color you chose in Windows") : t("Windar’s red and blue"), accent)}
      </section>
      <section aria-labelledby="s-language">
        <h2 id="s-language">{t("Language and formats")}</h2>
        {@render row(t("Language"), prefs.language === "system" ? t`As in Windows: ${LANGUAGES[prefs.windows.language]}` : t("In the app, the widget and notifications"), languages)}
        {@render row(t("Date format"), t`Today is ${shortDate(today)}`, dates)}
        {@render row(t("Time format"), t`For example ${timeText(new Date(2000, 0, 1, 15, 30))}`, clock)}
        {@render row(t("Week starts on"), t("In every view and in the widget"), week)}
      </section>
      <section aria-labelledby="s-calendar">
        <h2 id="s-calendar">{t("Calendar")}</h2>
        {@render row(t("Opening view"), t("When Windar starts"), view)}
        {@render row(t("Top bar"), t("Gets smaller by itself in a small window"), topBar)}
        {@render row(t("Default calendar"), t("Where new events go"), calendar)}
        {@render row(t("Week numbers"), t("Beside the weeks of the Month view"), weekNumbers)}
        {@render row(t("Second time zone"), t("Its hours beside yours, where days have columns"), secondZone)}
      </section>
      <section aria-labelledby="s-reminders">
        <h2 id="s-reminders">{t("Reminders")}</h2>
        {@render row(t("Default reminder"), t("When an event has none"), reminder)}
      </section>
      <section aria-labelledby="s-widget">
        <h2 id="s-widget">{t("Widget")}</h2>
        {@render row(t("Size"), t("Of the whole widget"), size)}
        {@render row(t("Hide at the screen edge"), t("Slides away until you point at it"), edge)}
      </section>
      <section aria-labelledby="s-app">
        <h2 id="s-app">App</h2>
        {@render row(t("Start with Windows"), t("Opens the widget when you sign in"), startup)}
        {@render row(t("New event from anywhere"), t("Also while you use other programs"), shortcut)}
        {@render row(t("Refresh every"), t("Changes you make are sent at once"), refresh)}
        {@render row(t("Files"), t("For troubleshooting"), files)}
      </section>
    </div>
    <SettingsPreview {today} {events} />
  </div>
</div>

<style>
  .page {
    container: page / inline-size;
    max-width: 1100px;
    padding: 24px 20px 32px;
  }
  .columns {
    display: grid;
    grid-template-columns: minmax(0, 8fr) minmax(0, 5fr);
    align-items: start;
    gap: 20px;
  }
  @container page (max-width: 660px) {
    .columns {
      grid-template-columns: minmax(0, 1fr);
    }
  }
  .groups {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }
  section {
    border-radius: 16px;
    background: var(--card);
    overflow: hidden;
    animation: rise 380ms cubic-bezier(0.2, 0.8, 0.2, 1) backwards;
  }
  section:nth-child(2) {
    animation-delay: 60ms;
  }
  section:nth-child(3) {
    animation-delay: 120ms;
  }
  section:nth-child(4) {
    animation-delay: 180ms;
  }
  section:nth-child(5) {
    animation-delay: 240ms;
  }
  section:nth-child(6) {
    animation-delay: 300ms;
  }
  @keyframes rise {
    from {
      opacity: 0;
      transform: translateY(14px);
    }
  }
  h2 {
    margin: 0;
    padding: 14px 16px;
    font-size: 15px;
    font-weight: 700;
  }
  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px 20px;
    min-height: 68px;
    box-sizing: border-box;
    padding: 12px 16px;
    border-top: 1px solid var(--edge);
  }
  .text {
    flex: 1 1 120px;
    min-width: 0;
    display: flex;
    flex-direction: column;
  }
  .name {
    font-weight: 600;
  }
  .hint {
    font-size: 13px;
    color: var(--text-dim);
  }
  .switch {
    display: grid;
    place-items: center;
    height: 40px;
  }
  .track {
    position: relative;
    width: 44px;
    height: 26px;
    border-radius: 13px;
    background: var(--off);
    transition: background 220ms ease;
  }
  .knob {
    position: absolute;
    top: 3px;
    left: 3px;
    width: 20px;
    height: 20px;
    border-radius: 50%;
    background: white;
    transition: transform 260ms cubic-bezier(0.3, 1.4, 0.5, 1);
  }
  .switch[aria-checked="true"] .track {
    background: #2ba84a;
  }
  .switch[aria-checked="true"] .knob {
    transform: translateX(18px);
  }
  .links {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .link {
    height: 38px;
    padding: 0 16px;
    border-radius: 999px;
    background: var(--raised-2);
    font-size: 14px;
    transition: background 140ms ease;
  }
  .link:hover {
    background: var(--raised-3);
  }
  .error {
    margin: 0 0 16px;
    padding: 9px 14px;
    border-radius: 10px;
    background: var(--error-bg);
    color: var(--error-text);
    font-size: 14px;
  }
  @media (prefers-reduced-motion: reduce) {
    section {
      animation: none;
    }
    .track,
    .knob,
    .link {
      transition: none;
    }
  }
</style>
