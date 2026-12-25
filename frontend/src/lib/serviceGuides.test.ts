import { describe, expect, it } from "vitest";
import {
  ACCOUNT_GUIDES,
  guideOf,
  hasOneClick,
  isLinkService,
  ONE_CLICK_GUIDES,
  SERVICE_IDS,
  SERVICES,
} from "./serviceGuides";

describe("service guides", () => {
  it("end with the step that connects the service in Windar", () => {
    const last = Object.fromEntries(SERVICE_IDS.map((id) => [id, SERVICES[id].steps.at(-1)?.action]));
    expect(last).toEqual({
      google: "signin",
      todoist: "token",
      github: "token",
      outlook: "link",
      icloud: "link",
      moodle: "link",
      link: "link",
    });
    for (const id of SERVICE_IDS) expect(isLinkService(id)).toBe(last[id] === "link");
  });

  it("offer to sign in to what can also be read from a link", () => {
    const last = Object.values(ACCOUNT_GUIDES).map((g) => [g.id, g.steps.at(-1)?.action]);
    expect(last).toEqual([
      ["google", "signin"],
      ["outlook", "microsoft"],
      ["icloud", "icloud"],
    ]);
    expect(guideOf("moodle", true)).toBe(SERVICES.moodle);
  });

  it("have a single step with Windar's own key, except for links and services without one", () => {
    for (const guide of Object.values(ONE_CLICK_GUIDES)) expect(guide.steps).toHaveLength(1);
    expect(guideOf("google", false, true)).toBe(ONE_CLICK_GUIDES.google);
    expect(guideOf("google", true, true)).toBe(ONE_CLICK_GUIDES.google);
    expect(guideOf("outlook", true, true)).toBe(ONE_CLICK_GUIDES.outlook);
    expect(guideOf("outlook", false, true)).toBe(SERVICES.outlook);
    expect(guideOf("icloud", true, true)).toBe(ACCOUNT_GUIDES.icloud);
    expect(SERVICE_IDS.filter((id) => hasOneClick(id, true))).toEqual([
      "google",
      "todoist",
      "github",
      "outlook",
    ]);
  });

  it("ask for the Google file before the sign-in, which needs it", () => {
    const actions = SERVICES.google.steps.map((s) => s.action).filter(Boolean);
    expect(actions).toEqual(["file", "signin"]);
  });

  it("explain every step and what to do when it fails", () => {
    for (const id of SERVICE_IDS) {
      for (const service of [SERVICES[id], guideOf(id, true), guideOf(id, true, true)]) {
        expect(service.id).toBe(id);
        expect(service.trouble.length).toBeGreaterThan(0);
        for (const step of service.steps) expect(step.text.length).toBeGreaterThan(0);
      }
    }
  });
});
