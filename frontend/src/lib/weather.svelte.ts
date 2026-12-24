/** The weather of the main window: asked for on opening, then now and then. */
import type { City, DataSource, WeatherReport } from "./types";

/** Python asks the service only when its forecast is half an hour old: also right after the PC wakes up. */
const CHECK_MS = 60_000;

export class WeatherState {
  /** Null until the first answer. */
  report = $state.raw<WeatherReport | null>(null);
  private run = 0;

  constructor(private readonly source: DataSource) {}

  async load(retry = false): Promise<void> {
    const run = ++this.run;
    try {
      const report = await this.source.weather(retry);
      if (run === this.run && !same(report, this.report)) this.report = report;
    } catch (err) {
      console.warn("weather not loaded", err);
    }
  }

  async setCity(city: City | null): Promise<void> {
    this.run++; // what was asked for the other city no longer counts
    await this.source.setWeatherCity(city);
    this.report = { city, forecast: null, offline: false };
    await this.load(true);
  }

  search(query: string): Promise<City[]> {
    return this.source.searchCities(query);
  }

  /** Keeps it up to date. Returns what stops it. */
  start(): () => void {
    const back = () => void this.load(true);
    const timer = setInterval(() => this.load(), CHECK_MS);
    window.addEventListener("online", back);
    this.load();
    return () => {
      clearInterval(timer);
      window.removeEventListener("online", back);
    };
  }
}

/** The one shown already: nothing has to be drawn again. */
function same(a: WeatherReport, b: WeatherReport | null): boolean {
  return (
    b !== null &&
    a.offline === b.offline &&
    a.city?.latitude === b.city?.latitude &&
    a.city?.longitude === b.city?.longitude &&
    a.forecast?.fetchedAt.getTime() === b.forecast?.fetchedAt.getTime()
  );
}
