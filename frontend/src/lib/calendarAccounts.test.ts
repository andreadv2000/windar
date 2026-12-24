import { expect, it } from "vitest";
import { accountOf, alwaysEmails, canMove, serviceOf } from "./calendarAccounts";

it("finds the account of a calendar", () => {
  expect(
    ["me@x.com", "google-2:me@y.com", "microsoft-1:AA==", "icloud-1:https://p.x/", "ics:l"].map(accountOf),
  ).toEqual(["google", "google-2", "microsoft-1", "icloud-1", "ics"]);
  expect(["me@x.com", "google-2:a", "microsoft-1:b", "icloud-3:c", "ics:l"].map(serviceOf)).toEqual([
    "google",
    "google",
    "microsoft",
    "icloud",
    "link",
  ]);
});

it("moves events only inside one Google account", () => {
  expect(canMove("a", "b")).toBe(true);
  expect(canMove("google-2:a", "google-2:b")).toBe(true);
  expect(canMove("a", "google-2:b")).toBe(false);
  expect(canMove("microsoft-1:a", "microsoft-1:b")).toBe(false);
  expect(canMove("microsoft-1:a", "microsoft-1:a")).toBe(true);
});

it("knows who always emails the guests", () => {
  expect(["a", "microsoft-1:b", "icloud-1:c"].map(alwaysEmails)).toEqual([null, "Outlook", "iCloud"]);
});
