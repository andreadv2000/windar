<script lang="ts">
import { onMount } from "svelte";
import { errorText, t } from "../../i18n";
import type { City } from "../../types";

/** The city whose weather is shown: looked for by name. */
interface Props {
  city: City | null;
  search: (query: string) => Promise<City[]>;
  /** Null: no weather any more. */
  onpick: (city: City | null) => Promise<void>;
  /** Back to the weather; left out while there is no city. */
  onback?: () => void;
}

let { city, search, onpick, onback }: Props = $props();

/** Wait for a pause in the typing. */
const DELAY_MS = 350;
const MIN_QUERY = 2;

let field: HTMLInputElement;
let query = $state("");
let found = $state.raw<City[] | null>(null);
let error = $state<string | null>(null);
let run = 0;

$effect(() => {
  const text = query.trim();
  const mine = ++run;
  error = null;
  if (text.length < MIN_QUERY) {
    found = null;
    return;
  }
  const timer = setTimeout(async () => {
    try {
      const cities = await search(text);
      if (mine === run) found = cities;
    } catch (err) {
      if (mine !== run) return;
      found = null;
      error = errorText(err);
    }
  }, DELAY_MS);
  return () => clearTimeout(timer);
});

const whereabouts = (c: City) => [c.region, c.country].filter((x) => x && x !== c.name).join(", ");

function pick(chosen: City | null): void {
  onpick(chosen).catch((err: unknown) => (error = errorText(err)));
}

onMount(() => field.focus());
</script>

<div class="picker">
  <h2>{city ? t("Change city") : t("Weather in your city")}</h2>
  <p class="hint">
    {t("Windar asks Open-Meteo for it with the city’s coordinates and your time zone. Your events stay on this PC.")}
  </p>
  <input
    bind:this={field}
    bind:value={query}
    type="search"
    placeholder={t("Search for a city")}
    aria-label={t("Search for a city")}
    spellcheck="false"
    autocomplete="off"
    onkeydown={(e) => e.key === "Enter" && found?.length && pick(found[0])}
  />
  <div class="found" aria-live="polite">
    {#if error}
      <p class="error" role="alert">{error}</p>
    {:else if found?.length === 0}
      <p class="none">{t("No city with this name")}</p>
    {/if}
    {#each found ?? [] as c, i (i)}
      <button class="city" onclick={() => pick(c)}><b>{c.name}</b><span>{whereabouts(c)}</span></button>
    {/each}
  </div>
  {#if city}
    <div class="foot">
      <button class="link" onclick={onback}>{t("Back")}</button>
      <button class="link" onclick={() => pick(null)}>{t`Remove ${city.name}`}</button>
    </div>
  {/if}
</div>

<style>
  .picker {
    padding: 16px 18px 14px;
  }
  h2 {
    margin: 0 0 4px;
    font-size: 16px;
    font-weight: 650;
  }
  p {
    margin: 0;
    font-size: 13px;
    line-height: 18px;
    color: var(--muted);
  }
  input {
    width: 100%;
    height: 40px;
    margin: 12px 0 6px;
    padding: 0 14px;
    box-sizing: border-box;
    border: 1px solid var(--edge-2);
    border-radius: 999px;
    background: var(--field);
    color: var(--text);
    font: inherit;
    font-size: 14px;
  }
  .found {
    margin: 0 -8px;
  }
  .found p {
    padding: 6px 8px;
  }
  .found .error {
    color: var(--error);
  }
  .city {
    display: flex;
    align-items: baseline;
    gap: 8px;
    width: 100%;
    padding: 7px 10px;
    border: 0;
    border-radius: 9px;
    background: none;
    font-size: 14px;
    text-align: left;
  }
  .city:hover {
    background: var(--raised-2);
  }
  .city b {
    font-weight: 600;
  }
  .city span {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-size: 13px;
    color: var(--muted);
  }
  .foot {
    display: flex;
    justify-content: space-between;
    margin-top: 8px;
    padding-top: 9px;
    border-top: 1px solid var(--line);
  }
  .link {
    padding: 0;
    border: 0;
    background: none;
    font-size: 12.5px;
    color: var(--muted);
  }
  .link:hover {
    color: var(--text);
    text-decoration: underline;
  }
</style>
