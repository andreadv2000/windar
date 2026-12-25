<script lang="ts">
import { onMount } from "svelte";
import { count, errorText, t } from "../../i18n";
import type { DataSource, ShowOption } from "../../types";
import AccountRow from "./AccountRow.svelte";
import ShowSwitch from "./ShowSwitch.svelte";

/** GitHub's row in "My calendars": what to show, and a switch for each repository to show it from. */
interface Props {
  accounts: DataSource;
  /** Milestones, reviews and releases. */
  kinds: ShowOption[];
  /** The repositories chosen so far: known before the list of all of them. */
  chosen: ShowOption[];
  onkind: (kind: ShowOption) => void;
  /** Saves a change, then reloads Windar's data. */
  change: <T>(action: (source: DataSource) => Promise<T>) => Promise<T>;
  /** With Windar's app: what it can see is chosen on GitHub. */
  signedIn: boolean;
  open: boolean;
  /** Just connected: outlined. */
  fresh: boolean;
  index: number;
  ontoggle: () => void;
}

let { accounts, kinds, chosen, onkind, change, signedIn, open, fresh, index, ontoggle }: Props = $props();

let repositories = $state<ShowOption[] | null>(null);
let query = $state("");
let error = $state<string | null>(null);

async function load(): Promise<void> {
  error = null;
  try {
    repositories = await accounts.githubRepositories();
  } catch (err) {
    error = errorText(err);
  }
}
onMount(load);

/** The user is on GitHub's page: the list is read again when they come back. */
let choosing = false;
async function chooseOnGitHub(): Promise<void> {
  error = null;
  try {
    await accounts.chooseGitHubRepositories();
    choosing = true;
  } catch (err) {
    error = errorText(err);
  }
}
function comeBack(): void {
  if (!choosing) return;
  choosing = false;
  void load();
}

const shown = $derived((repositories ?? chosen).filter((r) => r.shown));
const listed = $derived(
  (repositories ?? []).filter((r) => r.name.toLowerCase().includes(query.trim().toLowerCase())),
);
const counted = $derived(
  repositories
    ? t`${shown.length} of ${count(repositories.length, "repository")}`
    : count(shown.length, "repository"),
);

/** The switches move at once, and go back if the change fails. */
async function choose(changed: ShowOption[], on: boolean): Promise<void> {
  error = null;
  for (const repository of changed) repository.shown = on;
  const keys = changed.map((r) => r.key);
  try {
    // Turned off it is not one of the chosen any more, so it leaves the side menu too.
    await change((s) => (on ? s.setAllShown(keys, true) : s.forgetShown(keys)));
  } catch (err) {
    for (const repository of changed) repository.shown = !on;
    error = errorText(err);
  }
}
</script>

<svelte:window onfocus={comeBack} />

<AccountRow
  service="github"
  title="GitHub"
  of={t("Read-only")}
  {shown}
  {counted}
  note={error && !repositories ? error : undefined}
  {open}
  {fresh}
  {index}
  {ontoggle}
>
  <p class="about">{t("What to show")}</p>
  <div class="grid">
    {#each kinds as kind (kind.key)}
      <ShowSwitch option={kind} name={t(kind.name)} onclick={() => onkind(kind)} />
    {/each}
  </div>
  <p class="about">{t("From these repositories")}</p>
  {#if error}
    <p class="error" role="alert">{error}</p>
    {#if !repositories}<button class="again" onclick={load}>{t("Try again")}</button>{/if}
  {/if}
  {#if repositories?.length}
    <input
      class="search"
      type="search"
      placeholder={t("Find a repository")}
      aria-label={t("Find a repository")}
      bind:value={query}
    />
    <div class="grid list">
      {#each listed as repository (repository.key)}
        <ShowSwitch option={repository} onclick={() => choose([repository], !repository.shown)} />
      {:else}
        <p class="about">{t("No repository has this name.")}</p>
      {/each}
    </div>
    <!-- No "Show all": there can be hundreds, and Windar would read every one. -->
    {#if shown.length > 1}
      <button class="all" onclick={() => choose(shown, false)}>{t("Hide all")}</button>
    {/if}
  {:else if repositories}
    <p class="about">
      {signedIn ? t("Choose on GitHub which repositories Windar can read.") : t("This token cannot see any repository.")}
    </p>
  {:else if !error}
    <p class="about">{t("Loading your repositories…")}</p>
  {/if}
  {#if signedIn}
    <button class="again" title={t("Opens in your browser")} onclick={chooseOnGitHub}>
      {t("Choose repositories on GitHub")}
    </button>
  {/if}
</AccountRow>

<style>
  .grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    column-gap: 28px;
  }
  @container page (max-width: 620px) {
    .grid {
      grid-template-columns: minmax(0, 1fr);
    }
  }
  .list {
    max-height: 320px;
    overflow-y: auto;
  }
  .about,
  .error {
    margin: 0;
    padding: 8px 10px 4px;
    font-size: 13px;
    color: var(--text-dim);
  }
  .error {
    font-size: 14px;
    color: var(--error-text);
  }
  .search {
    display: block;
    box-sizing: border-box;
    width: calc(100% - 20px);
    height: 36px;
    margin: 4px 10px 8px;
    padding: 0 12px;
    border: 1px solid var(--edge-2);
    border-radius: 10px;
    background: var(--raised);
    color: var(--text);
    font-size: 14px;
  }
  .again {
    height: 32px;
    margin: 6px 10px 8px;
    padding: 0 14px;
    border: 1px solid var(--edge-2);
    border-radius: 999px;
    font-size: 13px;
  }
  .all {
    display: block;
    height: 30px;
    margin: 4px 0 0 auto;
    padding: 0 11px;
    border-radius: 999px;
    font-size: 13px;
    color: var(--text-soft);
  }
  .all:hover {
    background: var(--raised-2);
  }
</style>
