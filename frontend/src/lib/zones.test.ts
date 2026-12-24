import { afterEach, describe, expect, it } from "vitest";
import { DEFAULT_SETTINGS, prefs } from "./prefs.svelte";
import { inZone, isZone, zoneHour } from "./zones";

afterEach(() => void Object.assign(prefs, DEFAULT_SETTINGS));

describe("zones", () => {
  const moment = new Date("2026-12-22T14:00:00Z");

  it("give the time on another clock, also half an hour apart", () => {
    expect(zoneHour(moment, "America/New_York")).toBe("9 AM");
    expect(zoneHour(moment, "Asia/Kolkata")).toBe("7:30 PM");
    prefs.timeFormat = "24h";
    expect(zoneHour(moment, "Asia/Tokyo")).toBe("23:00");
  });

  it("can fall on another day", () => {
    expect(inZone(new Date("2026-12-22T16:00:00Z"), "Asia/Tokyo")).toEqual(new Date(2026, 11, 23, 1, 0));
  });

  it("are checked", () => {
    expect([isZone("Europe/Vienna"), isZone("Nowhere/Land"), isZone("")]).toEqual([true, false, false]);
  });
});
