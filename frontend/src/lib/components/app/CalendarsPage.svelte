<script lang="ts">
import { onMount } from "svelte";
import { count, errorText, t } from "../../i18n";
import { ACCOUNT_GUIDES, guideOf, isLinkService, SERVICE_IDS, SERVICES } from "../../serviceGuides";
import type {
  CalendarAccount,
  CalendarLink,
  ConnectionStatus,
  DataSource,
  ServiceId,
  ShowOption,
  ShowOptions,
} from "../../types";
import ServiceLogo from "./ServiceLogo.svelte";

/**
 * "My calendars", in place of the calendar: a switch for everything Windar can show, then the services,
 * the connected ones first. A service that is not connected opens its guide.
 */
interface Props {
  accounts: DataSource;
  /** Runs a change to the accounts, then reloads Windar's data. */
  change: <T>(action: (source: DataSource) => Promise<T>) => Promise<T>;
  /** The service just connected: its calendars are outlined. */
  fresh?: ServiceId | null;
  /** `account`: the guide to sign in, not the one for a link. */
  onguide: (service: ServiceId, account: boolean) => void;
}

let { accounts, change, fresh = null, onguide }: Props = $props();

let status = $state<ConnectionStatus | null>(null);
let options = $state<ShowOptions | null>(null);
let error = $state<string | null>(null);
let expanded = $state<ServiceId | null>(null);
let busy = $state(false);

async function refresh(): Promise<void> {
  try {
    // The status is instant; the lists ask Google and Todoist.
    status = await accounts.connectionStatus();
    options = await accounts.showOptions();
  } catch (err) {
    error = errorText(err);
  }
}
onMount(refresh);

const linksOf = (id: ServiceId): CalendarLink[] => status?.links.filter((l) => l.service === id) ?? [];

/** The accounts of a service that Windar signs in to. */
const accountsOf = (id: ServiceId): CalendarAccount[] =>
  status?.accounts.filter((a) => (a.service === "microsoft" ? "outlook" : a.service) === id) ?? [];

function isConnected(id: ServiceId): boolean {
  if (id === "todoist") return status?.todoist.connected ?? false;
  return accountsOf(id).length > 0 || linksOf(id).length > 0;
}

interface Group {
  key: string;
  title: string;
  /** Its account's address, when a service has more than one group. */
  of: string;
  /** null: its list could not be loaded. */
  list: ShowOption[] | null;
  note?: string;
}

/** The switches of a service: a group for each account, and one for its links. */
function groupsOf(id: ServiceId): Group[] {
  const title = id === "link" ? t("Calendar links") : t(SERVICES[id].name);
  if (id === "todoist") return [{ key: id, title, of: "", list: options?.todoist ?? null }];
  const all = [...(options?.google ?? []), ...(options?.accounts ?? [])];
  const groups: Group[] = accountsOf(id).map((account) => {
    const list = all.filter((o) => o.account === account.id);
    return {
      key: account.id,
      title,
      of: account.name,
      // Every account has a calendar: an empty list is one that did not come.
      list: list.length ? list : null,
      note: account.connected ? undefined : t("Sign in again to see its calendars."),
    };
  });
  const keys = new Set(linksOf(id).map((l) => `ics:${l.id}`));
  const links = options?.links.filter((o) => keys.has(o.key)) ?? [];
  if (keys.size)
    groups.push({ key: `${id}-links`, title, of: groups.length ? t("From links") : "", list: links });
  return groups;
}

const connected = $derived(SERVICE_IDS.filter(isConnected));
const groups = $derived(connected.flatMap((id) => groupsOf(id).map((group) => ({ ...group, id }))));
// There can always be one more calendar link, so that one stays on offer.
const available = $derived(SERVICE_IDS.filter((id) => id === "link" || !isConnected(id)));

function summary(id: ServiceId): string {
  if (!options) return t("Loading…");
  if (needsSignIn(id)) return t("Sign in again");
  const lists = groupsOf(id).map((g) => g.list);
  if (lists.includes(null)) return t("Its list could not be loaded right now");
  const accounts = accountsOf(id).length;
  return (
    (accounts > 1 ? `${count(accounts, "account")}, ` : "") +
    count(lists.flatMap((l) => l ?? []).length, id === "todoist" ? "project" : "calendar") +
    (isLinkService(id) && !accounts ? t(", read-only") : "")
  );
}

const needsSignIn = (id: ServiceId): boolean => accountsOf(id).some((a) => !a.connected);

/** Everything of a service, sections included. */
const flat = (list: ShowOption[]): ShowOption[] => list.flatMap((o) => [o, ...o.children]);

/** The switches move at once; if the change fails they go back to what Windar really has. */
async function show(changed: ShowOption[], shown: boolean): Promise<void> {
  error = null;
  for (const option of changed) option.shown = shown;
  const keys = changed.map((o) => o.key);
  try {
    await change((s) => s.setAllShown(keys, shown));
  } catch (err) {
    await refresh();
    error = errorText(err);
  }
}

async function leave(action: (source: DataSource) => Promise<unknown>): Promise<void> {
  busy = true;
  error = null;
  try {
    await change(action);
    expanded = null;
  } catch (err) {
    error = errorText(err);
  }
  await refresh();
  busy = false;
}
</script>

<div class="page">
  <section aria-labelledby="shown-title">
    <div>
      <h2 id="shown-title">{t("Shown in Windar")}</h2>
      <p class="lead">{t("Turn a calendar off to hide it from the app and the widget. Nothing is deleted.")}</p>
    </div>
    {#if error}<p class="error" role="alert">{error}</p>{/if}
    {#if status && connected.length === 0}
      <div class="empty">
        <strong>{t("No calendars yet")}</strong>
        <span>{t("Pick a service below. Its guide takes you through every step.")}</span>
      </div>
    {:else if !options}
      <p class="lead">{t("Loading your calendars…")}</p>
    {/if}
    {#if options}
      <div class="groups">
        {#each groups as { id, key, title, of, list, note }, i (key)}
          {@const any = list ? flat(list).some((o) => o.shown) : false}
          <div class="group" class:fresh={fresh === id} style:animation-delay={`${i * 60}ms`}>
            <div class="group-head">
              <h3>{title}{#if of}<span class="of">{of}</span>{/if}</h3>
              {#if list && list.length > 1}
                <button class="all" onclick={() => show(flat(list), !any)}>{any ? t("Hide all") : t("Show all")}</button>
              {/if}
            </div>
            {#if list}
              {#each list as option (option.key)}
                {@render row(option, false)}
                {#each option.children as child (child.key)}
                  {@render row(child, true, !option.shown)}
                {/each}
              {:else}
                <p class="note">{t("Nothing to show yet.")}</p>
              {/each}
            {:else}
              <p class="note">{note ?? t("Could not load this list right now. Try again in a moment.")}</p>
            {/if}
          </div>
        {/each}
      </div>
    {/if}
  </section>

  <hr />

  <section aria-labelledby="services-title">
    <h2 id="services-title">{t("Services")}</h2>
    {#if connected.length}
      <div class="connected">
        {#each connected as id (id)}
          {@const service = SERVICES[id]}
          {@const open = expanded === id}
          <div class="service">
            <button class="service-row" aria-expanded={open} onclick={() => (expanded = open ? null : id)}>
              <ServiceLogo service={id} size={40} />
              <span class="text"><span class="name">{t(service.name)}</span><span class="hint">{summary(id)}</span></span>
              {#if !needsSignIn(id)}
                <span class="badge">
                  <svg viewBox="0 0 16 16" aria-hidden="true"><path d="m3 8.5 3.2 3.2L13 5" /></svg>{t("Connected")}
                </span>
              {/if}
              <svg class="chevron" class:open viewBox="0 0 12 12" aria-hidden="true"><path d="M3 4.5l3 3 3-3" /></svg>
            </button>
            <div class="fold" class:open inert={!open}>
              <div class="fold-inner">
                <div class="detail">
                  {#if accountsOf(id).length}
                    <p>{t(guideOf(id, true).leaving)}</p>
                    {#each accountsOf(id) as account (account.id)}
                      {@const name = account.name || t(service.name)}
                      <div class="link-row">
                        <span class="label">{name}</span>
                        <!-- iCloud has no sign-in page: its new password is given by connecting again. -->
                        {#if !account.connected && account.service !== "icloud"}
                          <button
                            class="outline"
                            disabled={busy}
                            aria-label={t`Sign in again to ${name}`}
                            onclick={() => leave((s) => s.signInAgain(account.id))}>{t("Sign in again")}</button
                          >
                        {/if}
                        <button
                          class="outline"
                          disabled={busy}
                          aria-label={t`Disconnect ${name}`}
                          onclick={() => leave((s) => s.disconnectAccount(account.id))}>{t("Disconnect")}</button
                        >
                      </div>
                    {/each}
                  {/if}
                  {#if linksOf(id).length || id === "todoist"}<p>{t(service.leaving)}</p>{/if}
                  {#if id === "todoist"}
                    <button class="outline" disabled={busy} onclick={() => leave((s) => s.disconnectTodoist())}>{t("Disconnect")}</button>
                  {:else}
                    {#each linksOf(id) as link (link.id)}
                      <div class="link-row">
                        <span class="dot" style:background={link.color} style:border-color={link.color}></span>
                        <span class="label">{link.name}</span>
                        <button
                          class="outline"
                          disabled={busy}
                          aria-label={t`Remove ${link.name}`}
                          onclick={() => leave((s) => s.removeCalendarLink(link.id))}>{t("Remove")}</button
                        >
                      </div>
                    {/each}
                    <div class="add">
                      {#if id in ACCOUNT_GUIDES}
                        <button class="outline" onclick={() => onguide(id, id !== "google" || (status?.google.connected ?? false))}>
                          {accountsOf(id).length ? t("Add another account") : t("Sign in to edit events")}
                        </button>
                      {/if}
                      {#if isLinkService(id)}
                        <button class="outline" onclick={() => onguide(id, false)}>
                          {linksOf(id).length ? t("Add another calendar") : t("Add a calendar from a link")}
                        </button>
                      {/if}
                    </div>
                  {/if}
                </div>
              </div>
            </div>
          </div>
        {/each}
      </div>
    {/if}
    {#if status}
      <div class="more">
        <h3>{t("Not connected yet")}</h3>
        <p class="lead">{t("Open one for a step-by-step guide.")}</p>
      </div>
      <div class="available">
        {#each available as id, i (id)}
          {@const service = guideOf(id, id !== "google")}
          <button class="card" style:animation-delay={`${i * 50}ms`} onclick={() => onguide(id, id !== "google")}>
            <ServiceLogo service={id} size={40} />
            <span class="text"><span class="name">{t(service.name)}</span><span class="hint">{t(service.kind)}</span></span>
            <span class="go">{t("Guide")}<svg viewBox="0 0 12 20" aria-hidden="true"><path d="m3 3 6 7-6 7" /></svg></span>
          </button>
        {/each}
      </div>
    {/if}
  </section>
</div>

{#snippet row(option: ShowOption, child: boolean, off = false)}
  <button
    class="row"
    class:child
    role="switch"
    aria-checked={option.shown}
    disabled={off}
    onclick={() => show([option], !option.shown)}
  >
    {#if !child}
      <span
        class="dot"
        style:border-color={option.color ?? "#8e8e93"}
        style:background={option.shown ? (option.color ?? "#8e8e93") : "transparent"}
      ></span>
    {/if}
    <span class="label">{option.name}</span>
    <span class="track"><span class="knob"></span></span>
  </button>
{/snippet}

<style>
  .page {
    container: page / inline-size;
    max-width: 1240px;
    padding: 32px 40px 48px;
    animation: page-in 340ms cubic-bezier(0.2, 0.8, 0.2, 1) both;
  }
  section {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }
  h2 {
    margin: 0;
    font-size: 20px;
    line-height: 1.3;
    font-weight: 700;
  }
  h3 {
    margin: 0;
    font-size: 15px;
    font-weight: 700;
  }
  .lead {
    margin: 2px 0 0;
    font-size: 14px;
    color: var(--text-dim);
  }
  hr {
    height: 1px;
    margin: 30px 0;
    border: 0;
    background: var(--raised-2);
  }
  svg {
    flex-shrink: 0;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.8;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .error {
    margin: 0;
    padding: 9px 14px;
    border-radius: 10px;
    background: var(--error-bg);
    color: var(--error-text);
    font-size: 14px;
  }
  .empty {
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding: 26px 28px;
    border: 1px dashed var(--edge-2);
    border-radius: 16px;
    font-size: 14px;
    color: var(--text-dim);
  }
  .empty strong {
    font-size: 16px;
    color: var(--text);
  }

  .groups,
  .available {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    align-items: start;
  }
  .groups {
    gap: 18px;
  }
  .available {
    gap: 12px;
  }
  @container page (max-width: 620px) {
    .groups,
    .available {
      grid-template-columns: minmax(0, 1fr);
    }
  }
  .group {
    border: 1px solid var(--card-edge);
    border-radius: 16px;
    background: var(--card);
    overflow: hidden;
    animation: item-in 380ms cubic-bezier(0.2, 0.8, 0.2, 1) both;
  }
  .group.fresh {
    border-color: light-dark(#4aa56b, #2f7d4b);
  }
  .group-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    min-height: 50px;
    padding: 0 16px;
  }
  .group-head h3 {
    min-width: 0;
    padding: 8px 0;
  }
  .of {
    display: block;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-size: 13px;
    font-weight: 400;
    color: var(--text-dim);
  }
  .add {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
  }
  .all {
    flex-shrink: 0;
    height: 30px;
    padding: 0 11px;
    margin-right: -11px;
    border-radius: 999px;
    font-size: 13px;
    color: var(--text-soft);
  }
  .all:hover {
    background: var(--raised-2);
  }
  .note {
    margin: 0;
    padding: 12px 16px 16px;
    border-top: 1px solid var(--edge);
    font-size: 14px;
    color: var(--text-dim);
  }
  .row {
    width: 100%;
    min-height: 48px;
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 0 16px;
    border-top: 1px solid var(--edge);
    text-align: left;
    transition: background 140ms ease;
  }
  .row:hover:not(:disabled) {
    background: var(--raised);
  }
  .row:focus-visible {
    outline-offset: -3px;
  }
  .row.child {
    min-height: 42px;
    padding-left: 39px;
    border-top: 0;
    font-size: 14px;
  }
  .row:disabled {
    opacity: 0.45;
  }
  .dot {
    width: 11px;
    height: 11px;
    flex-shrink: 0;
    box-sizing: border-box;
    border: 2px solid;
    border-radius: 50%;
    transition: background 200ms ease;
  }
  .label {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    color: var(--muted);
    transition: color 200ms ease;
  }
  .row[aria-checked="true"] .label,
  .link-row .label {
    color: var(--text);
  }
  .track {
    position: relative;
    width: 44px;
    height: 26px;
    flex-shrink: 0;
    border-radius: 13px;
    background: var(--off);
    transition: background 220ms ease;
  }
  .row[aria-checked="true"] .track {
    background: #2ba84a;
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
  .row[aria-checked="true"] .knob {
    transform: translateX(18px);
  }

  .connected {
    border-radius: 16px;
    background: var(--card);
    overflow: hidden;
  }
  .service + .service {
    border-top: 1px solid var(--edge);
  }
  .service-row {
    width: 100%;
    min-height: 68px;
    display: flex;
    align-items: center;
    gap: 16px;
    padding: 0 18px;
    text-align: left;
    transition: background 140ms ease;
  }
  .service-row:hover {
    background: var(--raised);
  }
  .service-row:focus-visible {
    outline-offset: -3px;
  }
  .text {
    flex: 1;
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
  .badge {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    height: 28px;
    padding: 0 12px 0 9px;
    border-radius: 999px;
    background: light-dark(#d8f1e0, #1e3a28);
    color: var(--green-text);
    font-size: 13px;
    font-weight: 600;
  }
  .badge svg {
    width: 13px;
    height: 13px;
    stroke-width: 2.4;
  }
  .chevron {
    width: 12px;
    height: 12px;
    color: var(--text-dim);
    transition: transform 260ms ease;
  }
  .chevron.open {
    transform: rotate(180deg);
  }
  .fold {
    display: grid;
    grid-template-rows: 0fr;
    visibility: hidden;
    transition:
      grid-template-rows 320ms cubic-bezier(0.2, 0.8, 0.2, 1),
      visibility 320ms;
  }
  .fold.open {
    grid-template-rows: 1fr;
    visibility: visible;
  }
  .fold-inner {
    min-height: 0;
    overflow: hidden;
  }
  .detail {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 12px;
    padding: 2px 18px 18px 74px;
    font-size: 14px;
  }
  .detail p {
    margin: 0;
    color: var(--text-dim);
  }
  .link-row {
    align-self: stretch;
    display: flex;
    align-items: center;
    gap: 12px;
  }
  .outline {
    height: 36px;
    padding: 0 15px;
    border: 1px solid var(--edge-2);
    border-radius: 999px;
    font-size: 14px;
    font-weight: 600;
  }
  .outline:hover:not(:disabled) {
    background: var(--raised-2);
  }
  .outline:disabled {
    opacity: 0.45;
  }

  .more {
    margin-top: 6px;
  }
  .card {
    min-height: 72px;
    display: flex;
    align-items: center;
    gap: 14px;
    padding: 0 18px 0 16px;
    border: 1px solid var(--edge);
    border-radius: 16px;
    text-align: left;
    transition: background 140ms ease;
    animation: item-in 380ms cubic-bezier(0.2, 0.8, 0.2, 1) both;
  }
  .card:hover {
    background: var(--raised);
  }
  .go {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: 13px;
    font-weight: 600;
    color: var(--text-soft);
    transition: transform 180ms ease;
  }
  .card:hover .go {
    transform: translateX(3px);
    color: var(--text);
  }
  .go svg {
    width: 7px;
    height: 12px;
    stroke-width: 2.6;
  }
  @keyframes page-in {
    from {
      opacity: 0;
      transform: translateX(28px);
    }
  }
  @keyframes item-in {
    from {
      opacity: 0;
      transform: translateY(10px);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .page,
    .page * {
      animation: none;
      transition: none;
    }
  }
</style>
