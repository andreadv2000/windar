<script lang="ts">
import { isThisYear } from "date-fns";
import { alwaysEmails } from "../../calendarAccounts";
import { plainText } from "../../calendarView";
import { eventTimeLabel, timeText } from "../../dates";
import { alertLabel, lengthLabel } from "../../eventDraft";
import { isLocked, repositoryOf, siteName } from "../../github";
import { count, errorText, format, t } from "../../i18n";
import type { Answer, Attendee, CalendarEvent, Scope, Task } from "../../types";
import ScopeChoice from "../ScopeChoice.svelte";

/** What a click on an event or task shows: everything about it, with edit and delete. */
type Common = {
  onshowday: (day: Date) => void;
  /** Makes a copy at the same time. */
  onduplicate?: () => void;
  /** Opens the edit form; absent when the item cannot be changed. */
  onedit?: () => void;
  /** Closes the details; absent when the container has its own close button. */
  onclose?: () => void;
};
type Props =
  | (Common & {
      kind: "event";
      event: CalendarEvent;
      calendarName: string;
      color: string;
      onopenlink: (url: string) => void;
      /** Absent when the event cannot be deleted (a read-only calendar). */
      ondelete?: (scope: Scope, notify: boolean) => Promise<void>;
      /** Saves it as an .ics file. */
      onexport?: () => void;
      /** Answer the invitation. */
      onanswer?: (answer: Answer, scope: Scope) => Promise<void>;
    })
  | (Common & {
      kind: "task";
      task: Task;
      projectName?: string;
      projectColor?: string;
      ontoggle: (taskId: string) => void;
      ondelete?: () => Promise<void>;
      subtasks?: Task[];
      /** The task this is a subtask of. */
      parent?: Task;
      onaddsubtask?: (content: string) => Promise<void>;
      /** Show another task in place of this one. */
      onopentask?: (task: Task) => void;
      /** Opens the page of a pull request. */
      onopenlink?: (url: string) => void;
    });

let props: Props = $props();

const TODOIST_RED = "#e44332";
const GITHUB_GREY = "#6e7781";
const PRIORITIES: Record<number, { label: string; name: string; color: string }> = {
  4: { label: "!!!", name: t("High"), color: "var(--high)" },
  3: { label: "!!", name: t("Medium"), color: "var(--medium)" },
  2: { label: "!", name: t("Low"), color: "var(--low)" },
  1: { label: "", name: t("None|priority"), color: "#8e8e93" },
};
const ANSWERS: Record<string, string> = $derived({
  accepted: t("yes"),
  tentative: t("maybe"),
  needsAction: t("waiting"),
  declined: t("no"),
});
const MY_ANSWER: Record<string, string> = {
  tentative: t("You said maybe"),
  needsAction: t("You have not answered yet"),
};
const REPLIES: { value: Answer; label: string }[] = [
  { value: "accepted", label: t("Yes") },
  { value: "tentative", label: t("Maybe") },
  { value: "declined", label: t("No") },
];

let confirming = $state(false);
let answering = $state(false);
/** The answer is for every event of the series. */
let answerAll = $state(false);
let showGuests = $state(false);
let subtask = $state("");
let adding = $state(false);
let error = $state<string | null>(null);

const repository = $derived(props.kind === "task" ? repositoryOf(props.task) : null);
const stripe = $derived(
  props.kind === "event" ? props.color : (props.projectColor ?? (repository ? GITHUB_GREY : TODOIST_RED)),
);
const source = $derived(
  props.kind === "event"
    ? [props.calendarName, props.event.link ? siteName(props.event.link) : ""].filter(Boolean).join(" · ")
    : repository
      ? `${repository} · GitHub`
      : t`${props.projectName ?? t("Inbox")} · Todoist`,
);

/** "Tuesday, Dec 22", with the year when it is not this one. */
const dayLabel = (d: Date) => format(d, isThisYear(d) ? "EEEE, MMM d" : "EEEE, MMM d, yyyy");

function when(event: CalendarEvent): string {
  return `${dayLabel(event.start)} · ${eventTimeLabel(event, event.start)}`;
}

function due(task: Task): string {
  if (!task.due) return t("No date");
  const day = dayLabel(task.due);
  const length = task.dueTime && task.durationMinutes ? ` · ${lengthLabel(task.durationMinutes)}` : "";
  return t`Due ${day}` + (task.dueTime ? ` · ${timeText(task.dueTime)}` : "") + length;
}

/** Whether the user is a guest who can answer (not the organizer). */
function invited(event: CalendarEvent): boolean {
  return (event.attendees ?? []).some((a) => a.me && !a.organizer);
}

function hasGuests(event: CalendarEvent): boolean {
  return event.canModify !== false && (event.attendees ?? []).some((a) => !a.me);
}

function guestsLine(guests: Attendee[]): string {
  const counts = new Map<string, number>();
  for (const g of guests)
    counts.set(ANSWERS[g.responseStatus], (counts.get(ANSWERS[g.responseStatus]) ?? 0) + 1);
  const parts = [t("yes"), t("maybe"), t("waiting"), t("no")]
    .filter((a) => counts.get(a))
    .map((a) => `${counts.get(a)} ${a}`);
  return `${count(guests.length, "guest")} · ${parts.join(", ")}`;
}

function initials(name: string): string {
  const words = name
    .replace(/@.*/, "")
    .split(/[\s._-]+/)
    .filter(Boolean);
  return ((words[0]?.[0] ?? "?") + (words[1]?.[0] ?? "")).toUpperCase();
}

function remindersLine(minutes: number[]): string {
  return t`Notify ${minutes.map((m) => (m === 0 ? t("at the start") : alertLabel(m))).join(t(" and "))}`;
}

async function remove(scope: Scope, notify: boolean): Promise<void> {
  await (props.kind === "event" ? props.ondelete?.(scope, notify) : props.ondelete?.());
}

async function reply(answer: Answer): Promise<void> {
  if (props.kind !== "event" || answering) return;
  answering = true;
  error = null;
  try {
    await props.onanswer?.(answer, answerAll ? "all" : "one");
  } catch (err) {
    error = t`Could not answer: ${errorText(err)}`;
  } finally {
    answering = false;
  }
}

async function addSubtask(e: SubmitEvent): Promise<void> {
  e.preventDefault();
  if (props.kind !== "task" || !subtask.trim() || adding) return;
  adding = true;
  error = null;
  try {
    await props.onaddsubtask?.(subtask.trim());
    subtask = "";
  } catch (err) {
    error = t`Could not add the subtask: ${errorText(err)}`;
  } finally {
    adding = false;
  }
}
</script>

<article class="details" style:--stripe={stripe}>
  <div class="stripe"></div>
  <div class="body">
    <div class="top">
      <span class="source"><span class="dot"></span>{source}</span>
      {#if props.onedit}
        <button class="icon" aria-label={t("Edit")} title={t("Edit")} onclick={props.onedit}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16v4z" /><path d="m13.5 6.5 4 4" /></svg>
        </button>
      {/if}
      {#if props.ondelete}
        <button class="icon danger" aria-label={t("Delete")} title={t("Delete")} aria-expanded={confirming} onclick={() => (confirming = !confirming)}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" /></svg>
        </button>
      {/if}
      {#if props.onclose}
        <button class="icon" aria-label={t("Close")} title={t("Close (Esc)")} onclick={props.onclose}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" /></svg>
        </button>
      {/if}
    </div>

    {#if props.kind === "event"}
      {@const event = props.event}
      <div class="title">
        <h2>{event.title}</h2>
        <p class="when">{when(event)}</p>
        {#if event.recurring || MY_ANSWER[event.responseStatus] || event.pending}
          <p class="sub">
            {[
              event.recurring ? t("Repeating event") : "",
              MY_ANSWER[event.responseStatus] ?? "",
              event.pending ? t("Not sent yet") : "",
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
        {/if}
      </div>

      {#if event.meetingLink}
        <button
          class="join"
          onclick={() => props.kind === "event" && event.meetingLink && props.onopenlink(event.meetingLink)}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="6" width="12" height="12" rx="2.5" /><path d="m15 10.5 6-3.5v10l-6-3.5" /></svg>
          {t("Join the meeting")}
        </button>
      {/if}

      {#if props.onanswer && invited(event)}
        <div class="answer" role="group" aria-label={t("Your answer")}>
          <span>{t("Going?")}</span>
          {#each REPLIES as r (r.value)}
            <button aria-pressed={event.responseStatus === r.value} disabled={answering} onclick={() => reply(r.value)}>
              {r.label}
            </button>
          {/each}
          {#if event.recurring}
            <label><input type="checkbox" bind:checked={answerAll} /> {t("All events")}</label>
          {/if}
        </div>
      {/if}

      {#if event.location || event.attendees?.length || event.reminders?.length || event.attachments?.length}
        <div class="card">
          {#if event.location}
            <div class="row">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21z" /><circle cx="12" cy="9.5" r="2.5" /></svg>
              <span class="text">{event.location}</span>
            </div>
          {/if}
          {#if event.attendees?.length}
            <div class="row">
              <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20c.8-3.5 3.4-5.5 6.5-5.5s5.7 2 6.5 5.5M16 4.5a3.5 3.5 0 0 1 0 7M18.5 14.8c1.6.8 2.7 2.5 3 5.2" /></svg>
              <span class="text guests">
                {guestsLine(event.attendees)}
                <span class="avatars">
                  {#each event.attendees.slice(0, 6) as guest, i (i)}
                    <span
                      class="avatar"
                      class:yes={guest.responseStatus === "accepted"}
                      title={`${guest.name}${guest.organizer ? t(" (organizer)") : ""} · ${ANSWERS[guest.responseStatus]}`}
                    >{initials(guest.name)}</span>
                  {/each}
                  <button class="more" aria-expanded={showGuests} onclick={() => (showGuests = !showGuests)}>
                    {showGuests ? t("Hide") : t("Show all")}
                  </button>
                </span>
                {#if showGuests}
                  <ul class="names">
                    {#each event.attendees as guest, i (i)}
                      <li title={guest.email ?? undefined}>
                        <span class="who">{guest.me ? t("You") : guest.name}{guest.organizer ? t(" (organizer)") : ""}</span>
                        <span class="muted">{ANSWERS[guest.responseStatus]}</span>
                      </li>
                    {/each}
                  </ul>
                {/if}
              </span>
            </div>
          {/if}
          {#if event.reminders?.length}
            <div class="row">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 8 3 8H3s3-1 3-8M10 20a2 2 0 0 0 4 0" /></svg>
              <span class="text">{remindersLine(event.reminders)}</span>
            </div>
          {/if}
          {#if event.attachments?.length}
            <div class="row">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m21 11.5-8.6 8.6a5 5 0 0 1-7-7l8.6-8.6a3.3 3.3 0 0 1 4.7 4.7l-8.6 8.6a1.7 1.7 0 0 1-2.4-2.4l8-8" /></svg>
              <span class="text">{event.attachments.join(", ")}</span>
            </div>
          {/if}
        </div>
      {/if}

      {#if event.description}
        <section class="notes">
          <h3>{t("Notes")}</h3>
          <p>{plainText(event.description)}</p>
        </section>
      {/if}

      <div class="links">
        <button onclick={() => props.onshowday(event.start)}>{t("Show day")}</button>
        {#if event.link}
          <button onclick={() => event.link && props.kind === "event" && props.onopenlink(event.link)}>
            {siteName(event.link) === "GitHub" ? t("Open on GitHub") : t("Open in Google Calendar")}
          </button>
        {/if}
        {#if props.onduplicate}<button onclick={props.onduplicate}>{t("Duplicate")}</button>{/if}
        {#if props.onexport}<button onclick={props.onexport}>{t("Export")}</button>{/if}
      </div>
    {:else}
      {@const task = props.task}
      {@const priority = PRIORITIES[task.priority] ?? PRIORITIES[1]}
      <div class="title task">
        {#if !isLocked(task)}
        <button
          class="check"
          role="checkbox"
          aria-checked={task.completed}
          aria-label={task.completed ? t("Reopen task") : t("Complete task")}
          title={task.completed ? t("Reopen") : t("Complete")}
          style:--check={priority.color}
          onclick={() => props.kind === "task" && props.ontoggle(task.id)}
        >
          {#if task.completed}
            <svg viewBox="0 0 14 14" aria-hidden="true"><path d="M3 7.5 5.5 10 11 4.5" /></svg>
          {/if}
        </button>
        {/if}
        <div>
          <h2 class:done={task.completed}>{task.content}</h2>
          <p class="when">{isLocked(task) ? t("Waiting for your review") : due(task)}</p>
          {#if task.dueString || task.pending}
            <p class="sub">
              {[task.dueString ? t`Repeats ${task.dueString}` : "", task.pending ? t("Not sent yet") : ""]
                .filter(Boolean)
                .join(" · ")}
            </p>
          {/if}
          {#if props.parent}
            {@const parent = props.parent}
            <p class="sub">
              {t("Part of")}
              <button class="inline" onclick={() => props.kind === "task" && props.onopentask?.(parent)}>{parent.content}</button>
            </p>
          {/if}
        </div>
      </div>

      {#if !isLocked(task)}
      <div class="card">
        <div class="row">
          <svg viewBox="0 0 24 24" aria-hidden="true" style:color={priority.color}><path d="M5 21V4M5 4h12l-2.5 4L17 12H5" /></svg>
          <span class="text">
            {t("Priority")}
            {#if priority.label}<b style:color={priority.color}>{priority.label}</b>{/if}
            <span class="muted">{t(priority.name).toLowerCase()}</span>
          </span>
        </div>
        <div class="row">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /></svg>
          <span class="text">{props.projectName ?? t("Inbox")}</span>
        </div>
        {#if task.labels?.length}
          <div class="row">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m20.5 13.5-7 7a2 2 0 0 1-2.8 0L3 12.8V3h9.8l7.7 7.7a2 2 0 0 1 0 2.8z" /><circle cx="7.5" cy="7.5" r="1.3" /></svg>
            <span class="text chips">
              {#each task.labels as label (label)}<span class="chip">{label}</span>{/each}
            </span>
          </div>
        {/if}
      </div>
      {/if}

      {#if task.description}
        <section class="notes">
          <h3>{t("Description")}</h3>
          <p>{task.description}</p>
        </section>
      {/if}

      {#if props.subtasks?.length || props.onaddsubtask}
        <section class="subtasks">
          <h3>{t("Subtasks")}</h3>
          {#each props.subtasks ?? [] as sub (sub.id)}
            <div class="subtask">
              <button
                class="check small"
                role="checkbox"
                aria-checked={sub.completed}
                aria-label={t`Complete ${sub.content}`}
                style:--check={(PRIORITIES[sub.priority] ?? PRIORITIES[1]).color}
                onclick={() => props.kind === "task" && props.ontoggle(sub.id)}
              >
                {#if sub.completed}<svg viewBox="0 0 14 14" aria-hidden="true"><path d="M3 7.5 5.5 10 11 4.5" /></svg>{/if}
              </button>
              <button class="name" class:done={sub.completed} onclick={() => props.kind === "task" && props.onopentask?.(sub)}>
                {sub.content}
              </button>
              {#if sub.due}<span class="muted">{format(sub.due, "MMM d")}</span>{/if}
            </div>
          {/each}
          {#if props.onaddsubtask}
            <form onsubmit={addSubtask}>
              <input placeholder={t("Add a subtask")} aria-label={t("Add a subtask")} maxlength="500" bind:value={subtask} />
              <button disabled={!subtask.trim() || adding}>{t("Add")}</button>
            </form>
          {/if}
        </section>
      {/if}

      <div class="links">
        {#if task.link && props.onopenlink}
          <button onclick={() => task.link && props.onopenlink?.(task.link)}>{t("Open on GitHub")}</button>
        {/if}
        {#if task.due}<button onclick={() => task.due && props.onshowday(task.due)}>{t("Show day")}</button>{/if}
        {#if props.onduplicate}<button onclick={props.onduplicate}>{t("Duplicate")}</button>{/if}
      </div>
    {/if}

    {#if confirming && props.ondelete}
      {@const event = props.kind === "event" ? props.event : null}
      <div class="confirm">
        <ScopeChoice
          title={props.kind === "event" ? t("Delete this event?") : t("Delete this task?")}
          text={event
            ? event.link
              ? t("It is also removed from Google Calendar.")
              : t("It is also removed from its calendar.")
            : t("It is also removed from Todoist, with its subtasks.")}
          scopes={event?.recurring ? ["one", "following", "all"] : []}
          guests={event !== null && hasGuests(event)}
          emailedBy={event && alwaysEmails(event.calendarId)}
          action="Delete"
          danger
          onpick={remove}
          oncancel={() => (confirming = false)}
        />
      </div>
    {/if}
    {#if error}
      <p class="error" role="alert">{error}</p>
    {/if}
  </div>
</article>

<style>
  .details {
    overflow: hidden;
    user-select: text;
  }
  .stripe {
    height: 5px;
    background: var(--stripe);
  }
  .body {
    padding: 12px 16px 16px;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  .top {
    display: flex;
    align-items: center;
    gap: 2px;
  }
  .source {
    flex: 1;
    min-width: 0;
    display: flex;
    align-items: center;
    gap: 7px;
    font-size: 13px;
    color: var(--muted);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .dot {
    flex-shrink: 0;
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: var(--stripe);
  }
  .icon {
    flex-shrink: 0;
    width: 32px;
    height: 32px;
    display: grid;
    place-items: center;
    border: 0;
    border-radius: 16px;
    background: none;
    color: var(--text-soft);
  }
  .icon:hover {
    background: var(--raised-2);
    color: var(--text);
  }
  .icon.danger {
    color: var(--red-text);
  }
  .icon svg {
    width: 17px;
    height: 17px;
  }
  svg {
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .title h2 {
    margin: 0;
    font-size: 21px;
    font-weight: 700;
    line-height: 1.25;
    overflow-wrap: anywhere;
  }
  h2.done {
    text-decoration: line-through;
    color: var(--muted);
  }
  .when {
    margin: 4px 0 0;
    font-size: 14px;
    color: var(--text-soft);
  }
  .sub {
    margin: 2px 0 0;
    font-size: 13px;
    color: var(--muted);
  }
  .title.task {
    display: flex;
    gap: 12px;
    align-items: flex-start;
  }
  .check {
    flex-shrink: 0;
    width: 24px;
    height: 24px;
    margin-top: 2px;
    padding: 0;
    display: grid;
    place-items: center;
    border: 2px solid var(--check);
    border-radius: 50%;
    background: color-mix(in srgb, var(--check) 14%, transparent);
  }
  .check[aria-checked="true"] {
    background: var(--check);
  }
  .check svg {
    width: 13px;
    height: 13px;
    stroke: white;
    stroke-width: 2.2;
  }
  .card {
    border-radius: 14px;
    background: var(--raised);
    padding: 0 12px;
  }
  .row {
    display: flex;
    align-items: flex-start;
    gap: 11px;
    padding: 11px 0;
    font-size: 14px;
  }
  .row + .row {
    border-top: 1px solid var(--edge);
  }
  .row > svg {
    flex-shrink: 0;
    width: 17px;
    height: 17px;
    margin-top: 1px;
    color: var(--muted);
  }
  .text {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .muted {
    color: var(--muted);
  }
  .guests {
    display: flex;
    flex-direction: column;
    gap: 7px;
  }
  .avatars {
    display: flex;
    gap: 5px;
    align-items: center;
  }
  .avatar {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    display: grid;
    place-items: center;
    font-size: 10px;
    font-weight: 700;
    background: var(--raised-3);
    user-select: none;
  }
  .avatar.yes {
    background: var(--blue);
    color: var(--on-accent);
  }
  .more {
    padding: 0 4px;
    border: 0;
    background: none;
    font-size: 12px;
    color: var(--muted);
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .chip {
    font-size: 12px;
    padding: 2px 9px;
    border-radius: 10px;
    background: var(--raised-2);
    color: var(--text-soft);
  }
  .subtasks h3,
  .notes h3 {
    margin: 0 0 5px;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--muted);
  }
  .notes p {
    margin: 0;
    font-size: 14px;
    line-height: 1.5;
    color: var(--text-soft);
    white-space: pre-line;
    overflow-wrap: anywhere;
    max-height: 9.5em;
    overflow-y: auto;
  }
  .links {
    display: flex;
    gap: 16px;
  }
  .links button {
    padding: 0;
    border: 0;
    background: none;
    font-size: 13px;
    color: var(--blue);
  }
  .links button:hover {
    text-decoration: underline;
  }
  .confirm {
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding: 12px;
    border-radius: 14px;
    background: rgb(255 69 58 / 0.12);
    border: 1px solid rgb(255 69 58 / 0.35);
    font-size: 13px;
    color: var(--text-soft);
  }
  .join {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 9px;
    height: 40px;
    border: 0;
    border-radius: 12px;
    background: var(--blue);
    color: var(--on-accent);
    font-size: 14px;
    font-weight: 600;
  }
  .join:hover {
    filter: brightness(1.1);
  }
  .join svg {
    width: 18px;
    height: 18px;
  }
  .answer {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    font-size: 14px;
  }
  .answer button {
    height: 32px;
    padding: 0 14px;
    border: 0;
    border-radius: 10px;
    background: var(--raised-2);
    font-size: 13.5px;
  }
  .answer button:hover {
    background: var(--raised-3);
  }
  .answer button[aria-pressed="true"] {
    background: var(--blue);
    color: var(--on-accent);
    font-weight: 600;
  }
  .answer label {
    display: flex;
    align-items: center;
    gap: 5px;
    font-size: 13px;
    color: var(--muted);
  }
  .names {
    margin: 0;
    padding: 0;
    list-style: none;
    max-height: 160px;
    overflow-y: auto;
  }
  .names li {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    padding: 3px 0;
    font-size: 13px;
  }
  .who {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .inline {
    padding: 0;
    border: 0;
    background: none;
    font-size: 13px;
    color: var(--blue);
    text-align: left;
  }
  .subtasks {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .subtask {
    display: flex;
    align-items: center;
    gap: 9px;
    font-size: 14px;
  }
  .check.small {
    width: 18px;
    height: 18px;
    margin: 0;
  }
  .check.small svg {
    width: 10px;
    height: 10px;
  }
  .name {
    flex: 1;
    min-width: 0;
    padding: 0;
    border: 0;
    background: none;
    text-align: left;
    overflow-wrap: anywhere;
  }
  .name.done {
    text-decoration: line-through;
    color: var(--muted);
  }
  .subtasks form {
    display: flex;
    gap: 6px;
  }
  .subtasks input {
    flex: 1;
    min-width: 0;
    height: 32px;
    padding: 0 11px;
    box-sizing: border-box;
    border: 0;
    border-radius: 9px;
    background: var(--raised);
    color: var(--text);
    font: inherit;
    font-size: 13.5px;
  }
  .subtasks form button {
    padding: 0 12px;
    border: 0;
    border-radius: 9px;
    background: var(--raised-2);
    font-size: 13px;
  }
  button:disabled {
    opacity: 0.6;
  }
  .error {
    margin: 0;
    font-size: 13px;
    color: var(--red-text);
  }
</style>
