import { mount } from "svelte";
import "./app.css";
import "./glass.css";
import App from "./App.svelte";
import DetailsPopup from "./DetailsPopup.svelte";
import { MockSource } from "./lib/mockSource";
import { isNative, PythonSource } from "./lib/pythonSource";
import { followLook } from "./lib/theme.svelte";
import MainApp from "./MainApp.svelte";

if (import.meta.env.DEV) document.documentElement.classList.add("dev");

const target = document.getElementById("app");
if (!target) throw new Error("Missing #app element");

followLook();

/** What this window shows: set by the app for its other windows, or ?view=… in the dev server. */
const params = window.__WINCAL_VIEW__ ?? Object.fromEntries(new URLSearchParams(location.search));
const view = params.view;

function mainProps() {
  const native = isNative();
  return { native, source: native ? new PythonSource() : new MockSource() };
}

function detailsProps() {
  const native = isNative();
  return {
    kind: params.kind === "task" ? ("task" as const) : ("event" as const),
    id: params.id ?? "",
    day: params.day ?? "",
    native,
    source: native ? new PythonSource() : new MockSource(),
  };
}

export default view === "app"
  ? mount(MainApp, { target, props: mainProps() })
  : view === "details"
    ? mount(DetailsPopup, { target, props: detailsProps() })
    : mount(App, { target });
