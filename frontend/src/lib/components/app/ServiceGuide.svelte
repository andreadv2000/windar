<script lang="ts" module>
import type { ServiceId } from "../../types";

/** Steps ticked off, kept while Windar runs: you go back and forth between a guide and the browser. */
const progress = new Map<string, { done: boolean[]; open: number }>();
</script>

<script lang="ts">
import { count, errorText, language, type Noun, t } from "../../i18n";
import { onMount } from "svelte";
import { ACCOUNT_GUIDES, guideOf, hasOneClick, isLinkService, LINK_COLORS } from "../../serviceGuides";
import type { DataSource, HelpTopic } from "../../types";
import ServiceLogo from "./ServiceLogo.svelte";

/** The step-by-step guide to connect one service, ending with the step that connects it. Where Windar has a
 * key of its own there is only that step, and the full guide is for who prefers their own key. */
interface Props {
  service: ServiceId;
  /** Its guide in ACCOUNT_GUIDES. */
  account: boolean;
  /** Outlook and iCloud: the other way to connect. */
  onway: (account: boolean) => void;
  accounts: DataSource;
  /** Runs a change to the accounts, then reloads Windar's data. */
  change: <T>(action: (source: DataSource) => Promise<T>) => Promise<T>;
  /** Connected, and the user wants to pick what to show. */
  onfinish: () => void;
}

let { service: id, account, onway, accounts, change, onfinish }: Props = $props();

// The page is made anew for each service ({#key} in MainApp), so what it starts from never changes.
// svelte-ignore state_referenced_locally
const place = `${id} ${account}`;
/** With Windar's own key. null: not known yet whether it has one. */
// svelte-ignore state_referenced_locally
let oneClick = $state<boolean | null>(hasOneClick(id, account) ? null : false);
/** The user can choose between Windar's key and their own. */
let canChoose = $state(false);
const service = $derived(guideOf(id, account, oneClick === true));
// svelte-ignore state_referenced_locally
const twoWays = isLinkService(id) && id in ACCOUNT_GUIDES;
const saved = progress.get(place);
/** Of the full guide. */
// svelte-ignore state_referenced_locally
let done = $state<boolean[]>(saved?.done ?? guideOf(id, account).steps.map(() => false));
/** The unfolded step, -1 for none. */
let open = $state(saved?.open ?? 0);
let fileAdded = $state(false);
let busy = $state(false);
let error = $state<string | null>(null);
let success = $state<{ title: string; info: string } | null>(null);

/** To type on GitHub's page, while Windar waits for that. */
let code = $state<string | null>(null);
let token = $state("");
let clientId = $state("");
let appleId = $state("");
let password = $state("");
// svelte-ignore state_referenced_locally
let linkName = $state(isLinkService(id) && id !== "link" ? service.name : "");
let linkUrl = $state("");
let linkColor = $state(LINK_COLORS[0].value);

const doneCount = $derived(done.filter(Boolean).length);

$effect(() => {
  progress.set(place, { done: $state.snapshot(done), open });
});

onMount(async () => {
  if (oneClick === false) return;
  try {
    const status = await accounts.connectionStatus();
    canChoose = status[id === "outlook" ? "microsoft" : (id as "google" | "todoist" | "github")].oneClick;
    // The user's key from an earlier sign-in is still there: only the sign-in is left.
    fileAdded = id === "google" && !account && status.google.configured;
    if (fileAdded && doneCount === 0) {
      const { steps } = guideOf(id, account);
      done = steps.map((s) => s.action !== "signin");
      open = steps.length - 1;
    }
  } catch (err) {
    error = errorText(err);
  }
  oneClick = canChoose;
});

function finishStep(i: number): void {
  done[i] = true;
  open = i + 1;
}

function help(topic: HelpTopic): void {
  accounts.openHelp(topic).catch((err: unknown) => (error = errorText(err)));
}

/** Runs what a step does in Windar; if it fails, the reason stays under its button. */
async function run(action: () => Promise<void>): Promise<void> {
  if (busy) return;
  busy = true;
  error = null;
  try {
    await action();
  } catch (err) {
    error = errorText(err);
  } finally {
    busy = false;
  }
}

const chooseFile = (i: number) =>
  run(async () => {
    if (!(await change((s) => s.chooseGoogleClientFile(account)))) return;
    fileAdded = true;
    finishStep(i);
  });

function choose(windars: boolean): void {
  oneClick = windars;
  error = null;
}

async function celebrate(title: string, howMany: () => Promise<string>): Promise<void> {
  let info = "";
  try {
    info = await howMany();
  } catch {
    // Connected all the same: the calendars page says what could not be loaded.
  }
  progress.delete(place);
  if (!oneClick) done = service.steps.map(() => true);
  success = { title, info };
}

const found = (n: number | undefined, what: Noun) => (n ? t`${count(n, what)} found` : "");

const signIn = () =>
  run(async () => {
    await change((s) => s.connectGoogle(account, oneClick === true));
    await celebrate(t("Google Calendar is connected"), async () =>
      found((await accounts.showOptions()).google?.length, "calendar"),
    );
  });

const connectAccount = (e?: SubmitEvent) => {
  e?.preventDefault();
  return run(async () => {
    if (service.id === "outlook") await change((s) => s.connectMicrosoft(oneClick ? "" : clientId.trim()));
    else await change((s) => s.connectICloud(appleId.trim(), password.trim()));
    password = "";
    const { name } = service;
    await celebrate(t`${name} is connected`, async () => {
      const prefix = service.id === "outlook" ? "microsoft-" : "icloud-";
      const all = (await accounts.showOptions()).accounts;
      return found(all.filter((o) => o.account?.startsWith(prefix)).length, "calendar");
    });
  });
};

const connectWithToken = (e: SubmitEvent) => {
  e.preventDefault();
  return run(async () => {
    if (service.id === "github") {
      await change((s) => s.connectGitHub(token));
      token = "";
      await celebrate(t`${service.name} is connected`, async () => t("Now choose the repositories to show."));
      return;
    }
    await joinTodoist(token);
  });
};

/** `secret`: the API token, empty for the browser. */
async function joinTodoist(secret: string): Promise<void> {
  await change((s) => s.connectTodoist(secret));
  token = "";
  await celebrate(t("Todoist is connected"), async () =>
    found((await accounts.showOptions()).todoist?.length, "project"),
  );
}

const signInToGitHub = () =>
  run(async () => {
    try {
      code = await accounts.startGitHubSignIn();
      await change((s) => s.finishGitHubSignIn());
    } finally {
      code = null;
    }
    await celebrate(t("GitHub is connected"), async () => t("Now choose the repositories to show."));
  });

async function copyCode(): Promise<void> {
  try {
    await navigator.clipboard.writeText(code ?? "");
  } catch {
    // It can be selected, or typed by hand.
  }
  help("github_device");
}

/** With Windar's own key. */
function signInOnce(): Promise<void> {
  if (id === "google") return signIn();
  if (id === "github") return signInToGitHub();
  return id === "todoist" ? run(() => joinTodoist("")) : connectAccount();
}

const signInLabel = $derived(
  id === "google"
    ? t("Sign in with Google")
    : id === "todoist"
      ? t("Sign in with Todoist")
      : id === "github"
        ? t("Sign in with GitHub")
        : t("Sign in with Microsoft"),
);

const addLink = (e: SubmitEvent) => {
  e.preventDefault();
  return run(async () => {
    if (!isLinkService(service.id)) return;
    const from = service.id;
    const name = linkName.trim();
    await change((s) => s.addCalendarLink(name, linkUrl.trim(), linkColor, from));
    linkUrl = "";
    await celebrate(t`${name} is connected`, async () => t("Read-only, from its link"));
  });
};

function focusOnMount(node: HTMLElement): void {
  node.focus({ preventScroll: true });
}
</script>

{#if oneClick !== null}
<div class="page">
  <div class="guide">
    <div class="intro">
      <ServiceLogo service={service.id} size={52} />
      <p>{t(service.intro)}</p>
      {#if language() !== "en" && !oneClick}<p>{t("The names of the buttons are those of the pages in English.")}</p>{/if}
    </div>

    {#if twoWays}
      <div class="ways" role="radiogroup" aria-label={t("How to connect")}>
        <button role="radio" aria-checked={account} onclick={() => account || onway(true)}>{t("Read and edit")}</button>
        <button role="radio" aria-checked={!account} onclick={() => account && onway(false)}>{t("Only read, from a link")}</button>
      </div>
    {/if}

    {#if oneClick}
      <div class="one-click">
        <ul>
          {#each service.steps[0].text as line (line)}<li>{t(line)}</li>{/each}
        </ul>
        {#if code}
          <p class="code" aria-label={t("Your code")}>{code}</p>
          <button class="primary" onclick={copyCode}>{t("Copy the code and open GitHub")}</button>
          <p class="waiting" role="status"><span class="spinner" aria-hidden="true"></span>{t("Waiting for the browser…")}</p>
        {:else}
        <button class="primary" disabled={busy} onclick={signInOnce}>
          {#if busy}<span class="spinner" aria-hidden="true"></span>{/if}
          {busy ? t("Waiting for the browser…") : signInLabel}
        </button>
        {/if}
        {#if error}<p class="error" role="alert">{error}</p>{/if}
      </div>
      <button class="text-link" disabled={busy} onclick={() => choose(false)}>{id === "todoist" ? t("Use an API token") : id === "github" ? t("Use an access token") : t("Use a key of your own")}</button>
    {:else}
    <div
      class="progress"
      role="progressbar"
      aria-label={t("Steps done")}
      aria-valuenow={doneCount}
      aria-valuemin="0"
      aria-valuemax={service.steps.length}
    >
      <span class="bar"><span style:width={`${(100 * doneCount) / service.steps.length}%`}></span></span>
      <span>{t`${doneCount} of ${service.steps.length} done`}</span>
    </div>

    <ol>
      {#each service.steps as step, i (i)}
        {@const isOpen = open === i}
        <li class:open={isOpen}>
          <button class="step" aria-expanded={isOpen} onclick={() => (open = isOpen ? -1 : i)}>
            <span class="number" class:done={done[i]} class:current={isOpen}>
              {#if done[i]}
                <svg class="pop" viewBox="0 0 16 16" role="img" aria-label={t("Done")}><path d="m3 8.5 3.2 3.2L13 5" /></svg>
              {:else}{i + 1}{/if}
            </span>
            <span class="step-title">{t(step.title)}</span>
          </button>
          <div class="fold" inert={!isOpen}>
            <div class="fold-inner">
              <div class="body">
                {#if step.path}
                  <div class="path">
                    {#each step.path as place, j (place)}
                      {#if j}<svg viewBox="0 0 12 20" aria-hidden="true"><path d="m3 3 6 7-6 7" /></svg>{/if}
                      <span
                        style:animation-duration={`${Math.max(3, step.path.length + 1) * 0.9}s`}
                        style:animation-delay={`${j * 0.9}s`}>{place}</span
                      >
                    {/each}
                  </div>
                {/if}
                <ul>
                  {#each step.text as line (line)}<li>{t(line)}</li>{/each}
                </ul>
                {#if step.links}
                  <div class="links">
                    {#each step.links as link (link.topic)}
                      <button class="outline" title={t("Opens in your browser")} onclick={() => help(link.topic)}>
                        {t(link.label)}
                        <svg viewBox="0 0 12 12" aria-hidden="true"
                          ><path d="M4.5 2.5H2.2v7.3h7.3V7.5M7 2h3v3M9.8 2.2 5.5 6.5" /></svg
                        >
                      </button>
                    {/each}
                  </div>
                {/if}

                {#if step.action === "file"}
                  <div class="inline">
                    <button class="primary" disabled={busy} onclick={() => chooseFile(i)}>
                      {fileAdded ? t("Replace file…") : t("Choose file…")}
                    </button>
                    {#if fileAdded}<span class="ok">{t("File added")}</span>{/if}
                  </div>
                {:else if step.action === "signin"}
                  <div class="inline">
                    <button class="primary" disabled={busy || !fileAdded} onclick={signIn}>
                      {#if busy}<span class="spinner" aria-hidden="true"></span>{/if}
                      {busy ? t("Waiting for the browser…") : t("Sign in with Google")}
                    </button>
                    {#if !fileAdded}<span class="hint">{t("Add the file in the step above first.")}</span>{/if}
                  </div>
                {:else if step.action === "microsoft"}
                  <form class="inline" onsubmit={connectAccount}>
                    <input
                      placeholder={t("Application (client) ID")}
                      aria-label={t("Application (client) ID")}
                      autocomplete="off"
                      spellcheck="false"
                      bind:value={clientId}
                    />
                    <button type="submit" class="primary" disabled={busy || !clientId.trim()}>
                      {#if busy}<span class="spinner" aria-hidden="true"></span>{/if}
                      {busy ? t("Waiting for the browser…") : t("Sign in with Microsoft")}
                    </button>
                  </form>
                {:else if step.action === "icloud"}
                  <form class="link-form" onsubmit={connectAccount}>
                    <input
                      type="email"
                      placeholder={t("Address of your Apple Account")}
                      aria-label={t("Address of your Apple Account")}
                      autocomplete="off"
                      bind:value={appleId}
                    />
                    <div class="inline">
                      <input
                        type="password"
                        placeholder={t("App-specific password")}
                        aria-label={t("App-specific password")}
                        autocomplete="off"
                        bind:value={password}
                      />
                      <button type="submit" class="primary" disabled={busy || !appleId.trim() || !password.trim()}>
                        {busy ? t("Checking…") : t("Connect")}
                      </button>
                    </div>
                  </form>
                {:else if step.action === "token"}
                  <form class="inline" onsubmit={connectWithToken}>
                    <input
                      type="password"
                      placeholder={service.id === "github" ? t("Paste your access token") : t("Paste your API token")}
                      aria-label={service.id === "github" ? t("GitHub access token") : t("Todoist API token")}
                      autocomplete="off"
                      bind:value={token}
                    />
                    <button type="submit" class="primary" disabled={busy || !token.trim()}>
                      {busy ? t("Checking…") : t("Connect")}
                    </button>
                  </form>
                {:else if step.action === "link"}
                  <form class="link-form" onsubmit={addLink}>
                    <div class="inline">
                      <input placeholder={t("Name")} aria-label={t("Calendar name")} maxlength="100" bind:value={linkName} />
                      <div class="colors" role="radiogroup" aria-label={t("Color")}>
                        {#each LINK_COLORS as color (color.value)}
                          <button
                            type="button"
                            role="radio"
                            aria-checked={linkColor === color.value}
                            aria-label={t(color.name)}
                            style:background={color.value}
                            onclick={() => (linkColor = color.value)}
                          ></button>
                        {/each}
                      </div>
                    </div>
                    <div class="inline">
                      <input
                        placeholder={t("https://… or webcal://…")}
                        aria-label={t("Calendar link")}
                        autocomplete="off"
                        spellcheck="false"
                        bind:value={linkUrl}
                      />
                      <button type="submit" class="primary" disabled={busy || !linkName.trim() || !linkUrl.trim()}>
                        {busy ? t("Checking…") : t("Add")}
                      </button>
                    </div>
                  </form>
                {:else}
                  <button class="outline" onclick={() => finishStep(i)}>{t("Done, next step")}</button>
                {/if}
                {#if error && isOpen}<p class="error" role="alert">{error}</p>{/if}
              </div>
            </div>
          </div>
        </li>
      {/each}
    </ol>
    {#if canChoose}
      <button class="text-link" disabled={busy} onclick={() => choose(true)}>{t("Sign in without a key")}</button>
    {/if}
    {/if}
  </div>

  <aside>
    <section>
      <h3>{t("Before you start")}</h3>
      <ul>{#each service.need as line (line)}<li>{t(line)}</li>{/each}</ul>
    </section>
    <section>
      <h3>{t("What Windar can do")}</h3>
      <ul>{#each service.access as line (line)}<li>{t(line)}</li>{/each}</ul>
    </section>
    <section>
      <h3>{t("If something goes wrong")}</h3>
      <dl>
        {#each service.trouble as trouble (trouble.problem)}<div><dt>{t(trouble.problem)}</dt><dd>{t(trouble.fix)}</dd></div>{/each}
      </dl>
    </section>
    {#if !oneClick}
      <!-- About making a key. -->
      <button class="text-link" title={t("Opens in your browser")} onclick={() => help(service.help.topic)}>
        {t(service.help.label)}
      </button>
    {/if}
  </aside>
</div>
{/if}

{#if success}
  <div class="success">
    <div role="status">
      <div class="mark">
        <span class="halo"></span>
        <span class="disc pop"
          ><svg viewBox="0 0 24 24" aria-hidden="true"><path class="draw" d="m5 12.5 4.5 4.5L19 7.5" /></svg></span
        >
      </div>
      <h2>{success.title}</h2>
      {#if success.info}<p>{success.info}</p>{/if}
      <button class="primary" use:focusOnMount onclick={onfinish}>{t("Choose what to show")}</button>
    </div>
  </div>
{/if}

<style>
  .page {
    container: page / inline-size;
    max-width: 1240px;
    padding: 30px 40px 48px;
    display: flex;
    flex-wrap: wrap;
    gap: 36px;
    align-items: flex-start;
    animation: page-in 340ms cubic-bezier(0.2, 0.8, 0.2, 1) both;
    user-select: text;
  }
  .guide {
    flex: 1 1 480px;
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 22px;
  }
  aside {
    flex: 0 1 290px;
    min-width: 260px;
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 26px;
    padding-top: 6px;
    font-size: 14px;
    line-height: 1.5;
    color: var(--text-soft);
  }
  h3 {
    margin: 0 0 8px;
    font-size: 15px;
    font-weight: 700;
    color: var(--text);
  }
  ul {
    margin: 0;
    padding-left: 18px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    list-style: disc;
  }
  dl {
    margin: 0;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  dt {
    font-weight: 600;
    color: var(--text);
  }
  dd {
    margin: 0;
  }
  svg {
    flex-shrink: 0;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.8;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .intro {
    display: flex;
    align-items: center;
    gap: 16px;
  }
  .intro p {
    margin: 0;
    max-width: 580px;
    font-size: 16px;
    line-height: 1.45;
    color: var(--text-soft);
  }
  .ways {
    align-self: flex-start;
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    padding: 4px;
    border-radius: 14px;
    background: var(--raised-2);
  }
  .ways button {
    min-height: 34px;
    padding: 0 16px;
    border-radius: 10px;
    font-size: 14px;
    font-weight: 600;
    color: var(--text-soft);
    transition: background 180ms ease;
  }
  .ways button[aria-checked="true"] {
    background: var(--field);
    color: var(--text);
  }
  .one-click {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 18px;
    padding: 20px;
    border-radius: 16px;
    background: var(--card);
    line-height: 1.5;
    color: var(--text-soft);
  }
  .code {
    margin: 0;
    font-size: 30px;
    font-weight: 700;
    letter-spacing: 0.12em;
    font-variant-numeric: tabular-nums;
    color: var(--text);
  }
  .waiting {
    margin: 0;
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 14px;
  }
  .guide > .text-link {
    align-self: flex-start;
    font-size: 14px;
  }
  .link-form > input {
    flex: none;
  }
  .progress {
    display: flex;
    align-items: center;
    gap: 14px;
    font-size: 13px;
    font-variant-numeric: tabular-nums;
    color: var(--text-dim);
  }
  .bar {
    flex: 1;
    height: 6px;
    border-radius: 3px;
    background: var(--raised-2);
    overflow: hidden;
  }
  .bar span {
    display: block;
    height: 100%;
    border-radius: 3px;
    background: #30d158;
    transition: width 420ms cubic-bezier(0.2, 0.8, 0.2, 1);
  }
  ol {
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 10px;
    list-style: none;
  }
  ol > li {
    border-radius: 16px;
    background: var(--panel);
    transition: background 240ms ease;
  }
  ol > li.open {
    background: var(--card);
  }
  .step {
    width: 100%;
    min-height: 60px;
    display: flex;
    align-items: center;
    gap: 14px;
    padding: 10px 18px;
    border-radius: 16px;
    text-align: left;
    user-select: none;
  }
  .number {
    width: 30px;
    height: 30px;
    flex-shrink: 0;
    display: grid;
    place-items: center;
    border-radius: 50%;
    background: var(--raised-2);
    font-size: 14px;
    font-weight: 700;
    transition: background 240ms ease;
  }
  .number.current {
    background: var(--accent);
    color: var(--on-accent);
  }
  .number.done {
    background: #1f8a44;
    color: white;
  }
  .number svg {
    width: 15px;
    height: 15px;
    stroke-width: 2.6;
  }
  .step-title {
    font-size: 16px;
    font-weight: 600;
  }
  .fold {
    display: grid;
    grid-template-rows: 0fr;
    visibility: hidden;
    transition:
      grid-template-rows 320ms cubic-bezier(0.2, 0.8, 0.2, 1),
      visibility 320ms;
  }
  .open > .fold {
    grid-template-rows: 1fr;
    visibility: visible;
  }
  .fold-inner {
    min-height: 0;
    overflow: hidden;
  }
  .body {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 14px;
    padding: 0 20px 20px 62px;
    line-height: 1.5;
    color: var(--text-soft);
  }
  .path {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }
  .path span {
    padding: 4px 11px;
    border: 1px solid var(--edge);
    border-radius: 8px;
    background: var(--field);
    font-size: 13px;
  }
  /* The places light up one after the other, in the order to click them. */
  .open .path span {
    animation-name: here;
    animation-iteration-count: infinite;
    animation-fill-mode: both;
  }
  .path svg {
    width: 6px;
    height: 10px;
    stroke-width: 2.6;
    color: var(--muted);
  }
  .links,
  .inline {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }
  form {
    align-self: stretch;
  }
  .link-form {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  input {
    flex: 1 1 200px;
    min-width: 0;
    height: 42px;
    box-sizing: border-box;
    padding: 0 14px;
    border: 1px solid var(--edge-2);
    border-radius: 10px;
    background: var(--field);
    color: var(--text);
    font: inherit;
    font-size: 14px;
  }
  input::placeholder {
    color: var(--muted);
  }
  .colors {
    display: flex;
    gap: 9px;
    padding: 0 4px;
  }
  .colors button {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    box-shadow:
      0 0 0 2px var(--card),
      0 0 0 4px transparent;
    transition: box-shadow 180ms ease;
  }
  .colors button[aria-checked="true"] {
    box-shadow:
      0 0 0 2px var(--card),
      0 0 0 4px var(--text);
  }
  .outline {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    min-height: 36px;
    padding: 6px 15px;
    border: 1px solid var(--edge-2);
    border-radius: 999px;
    color: var(--text);
    font-size: 14px;
    font-weight: 600;
    user-select: none;
    transition: background 140ms ease;
  }
  .outline:hover {
    background: var(--raised-2);
  }
  .outline svg {
    width: 12px;
    height: 12px;
    stroke-width: 1.7;
  }
  .primary {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    height: 40px;
    padding: 0 18px;
    border-radius: 999px;
    background: var(--accent);
    color: var(--on-accent);
    font-size: 14px;
    font-weight: 600;
    user-select: none;
    transition: background 140ms ease;
  }
  .primary:hover:not(:disabled) {
    background: color-mix(in srgb, var(--accent) 88%, var(--on-accent));
  }
  .primary:disabled {
    opacity: 0.45;
  }
  .ok {
    font-weight: 600;
    color: var(--green-text);
  }
  .hint {
    font-size: 14px;
    color: var(--text-dim);
  }
  .error {
    margin: 0;
    padding: 9px 14px;
    border-radius: 10px;
    background: var(--error-bg);
    color: var(--error-text);
    font-size: 14px;
  }
  .text-link {
    padding: 0;
    text-align: left;
    color: var(--text);
    text-decoration: underline;
    text-decoration-color: var(--faint);
    text-underline-offset: 3px;
  }
  .text-link:hover {
    text-decoration-color: var(--text);
  }
  .spinner {
    width: 14px;
    height: 14px;
    box-sizing: border-box;
    border: 2px solid color-mix(in srgb, currentColor 35%, transparent);
    border-top-color: currentColor;
    border-radius: 50%;
    animation: spin 800ms linear infinite;
  }

  .success {
    position: absolute;
    inset: 72px 0 0;
    z-index: 5;
    display: grid;
    place-items: center;
    background: light-dark(rgb(247 247 248 / 0.94), rgb(20 20 20 / 0.92));
    text-align: center;
  }
  .success h2 {
    margin: 0;
    font-size: 26px;
    font-weight: 700;
  }
  .success p {
    margin: 8px 0 0;
    color: var(--text-soft);
  }
  .success .primary {
    margin-top: 22px;
  }
  .mark {
    position: relative;
    width: 92px;
    height: 92px;
    margin: 0 auto 20px;
  }
  .halo,
  .disc {
    position: absolute;
    inset: 0;
    border-radius: 50%;
  }
  .halo {
    background: #30d158;
    opacity: 0;
    animation: halo 900ms 120ms ease-out;
  }
  .disc {
    display: grid;
    place-items: center;
    background: #1f8a44;
    color: white;
  }
  .disc svg {
    width: 46px;
    height: 46px;
    stroke-width: 2.6;
  }
  .pop {
    animation: pop 460ms cubic-bezier(0.3, 1.5, 0.5, 1) both;
  }
  .draw {
    stroke-dasharray: 40;
    animation: draw 420ms 260ms ease-out both;
  }
  @keyframes page-in {
    from {
      opacity: 0;
      transform: translateX(28px);
    }
  }
  @keyframes here {
    0%,
    14% {
      background: light-dark(#fbd5d0, #5a2320);
      border-color: var(--red-text);
    }
    22%,
    100% {
      background: var(--field);
      border-color: var(--edge);
    }
  }
  @keyframes pop {
    from {
      opacity: 0;
      transform: scale(0.5);
    }
  }
  @keyframes draw {
    from {
      stroke-dashoffset: 40;
    }
    to {
      stroke-dashoffset: 0;
    }
  }
  @keyframes halo {
    from {
      opacity: 0.7;
      transform: scale(0.7);
    }
    to {
      opacity: 0;
      transform: scale(1.9);
    }
  }
  @keyframes spin {
    to {
      transform: rotate(360deg);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .page,
    .page *,
    .success * {
      animation: none;
      transition: none;
    }
  }
</style>
